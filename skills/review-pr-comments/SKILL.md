---
name: review-pr-comments
description: >
  Traite les commentaires de review d'un reviewer donné sur une PR GitHub, ou sur plusieurs PR
  d'une pile (stack de PR dont chaque base est la branche de la PR précédente) : lit chaque
  commentaire, évalue si le fix proposé n'a pas d'effet de bord fonctionnel que le reviewer
  aurait pu manquer, applique le fix avec un commit dédié (commits `fixup!` replacés par
  `rebase --autosquash --update-refs` dans le cas d'une pile), documente les pratiques
  généralisables mal spécifiées, puis répond à chaque commentaire sur GitHub. Utiliser quand
  l'utilisateur demande de traiter/adresser/répondre aux commentaires de review d'une PR ou
  d'une pile de PR (ex: "regarde la PR #22, traite les commentaires de alice").
---

## Variables

**Requises — demander à l'utilisateur si manquantes :**
- `PR_URL` ou `PR_NUMBER` — la pull request à traiter (ex: `https://github.com/<org>/<repo>/pull/22` ou `22`). Pour une pile, une liste de PR ou la PR du sommet de la pile.
- `REVIEWER_LOGIN` — le login GitHub dont on traite les commentaires (défaut : le compte `gh` courant,
  `gh api user --jq .login`)

**Optionnelle :**
- `REPLY_PREFIX` — préfixe à mettre devant chaque réponse postée sur GitHub (défaut: `CLAUDE:`)

## Règles valables dans tous les cas

- Ne jamais pousser (`git push`, avec ou sans force) sans avoir montré la commande exacte à
  l'utilisateur et obtenu son accord explicite, pour chaque push.
- Ne jamais lancer un rebase, un `reset`, un `branch -f`/`-D` ou toute commande qui réécrit ou
  supprime l'historique sans avoir montré la commande exacte et obtenu l'accord explicite de
  l'utilisateur, pour chaque commande. Un accord donné pour une commande ne vaut pas pour la
  suivante.
- Ne jamais faire de `git stash`, `checkout` qui écraserait des modifications, ou de résolution
  de conflit sans le dire à l'utilisateur.

## Étapes

1. **Documentation** : avant de toucher au code, lire la documentation du dépôt : `AGENTS.md` ou `CLAUDE.md`, puis les
   documents qu'ils désignent (architecture, style de code, outillage). Si le dépôt fournit
   un `docmap`, le lancer depuis la racine pour les trouver.
   Lire aussi la doc du package concerné.

2. **Récupérer les commentaires** — lister les commentaires inline de la PR, garder ceux de
   `REVIEWER_LOGIN`, regrouper ceux qui se répondent entre eux (un suivi qui affine ou remplace
   un commentaire précédent sur le même fichier compte comme un seul point à traiter).

3. **Détecter une pile** — `gh pr view <PR> --json baseRefName,headRefName,state`. Si la base
   est la branche d'une autre PR ouverte, ou si une autre PR ouverte a pour base la branche de cette PR
   (`gh pr list --base <headRefName>`), la PR fait partie d'une pile : suivre la section
   **Pile de PR** ci-dessous en plus des étapes suivantes.

4. **Comprendre le contexte** — pour chaque commentaire, lire le fichier visé en entier et tout
   ce qui en dépend (tests, README, contrat d'API, scripts de déploiement, catalogue de
   packages), pas seulement la ligne pointée.

5. **Évaluer avant de corriger** — pour chaque commentaire, se demander si la suggestion a un
   effet de bord fonctionnel que le reviewer pourrait avoir manqué. Si oui, le signaler à
   l'utilisateur plutôt que d'appliquer aveuglément. Sinon, corriger.

6. **Corriger et committer** — un commit par commentaire ou par groupe de commentaires étroitement
   liés, jamais tout en un seul gros commit. Répercuter chaque fix partout où c'est nécessaire
   pour rester cohérent (tests, doc, exemples). Dans une pile, ces commits sont des commits
   `fixup!` (voir **Pile de PR**).

7. **Documenter les pratiques généralisables** — si un commentaire révèle une règle valable pour
   tout le dépôt et absente/mal spécifiée dans `docs/`, l'ajouter au document existant pertinent
   dans le même commit que le fix, sans créer de nouveau document.

8. **Répondre sur GitHub** — préparer, pour chaque commentaire traité, une réponse dans son fil
   de discussion (pas un nouveau commentaire autonome), préfixée par `REPLY_PREFIX`, courte et
   factuelle, référençant le commit qui règle le point. Poster un commentaire sur GitHub est une
   action visible par d'autres : toujours demander la permission à l'utilisateur (montrer le
   texte exact de chaque réponse) avant de la poster. Ne jamais poster automatiquement, même en
   fin de skill. Dans une pile, ne préparer les réponses qu'après le push (les SHA des commits
   changent au rebase).

9. **Résumé final** — récapituler les commentaires traités et leurs commits, signaler les
   décisions de conception à valider, et rappeler qu'aucun test n'a été exécuté par l'agent —
   à faire par l'utilisateur avant de pousser/merger.

10. **Proposer des bonnes pratiques pour la doc** — relire l'ensemble des commentaires traités et
    chercher les bonnes pratiques générales qu'on peut en déduire, y compris celles qu'aucun
    commentaire ne formule seul mais que plusieurs commentaires partagent. Écarter celles déjà
    écrites dans `docs/` ou déjà ajoutées à l'étape 7. Pour chaque pratique retenue, proposer à
    l'utilisateur un résumé : la règle en une phrase, les commentaires dont elle vient, et le
    document `docs/` où l'ajouter. Ne rien écrire dans `docs/` sans l'accord de l'utilisateur.

## Pile de PR

Dans une pile, chaque PR a pour base la branche de la PR du dessous, et chaque PR sera
squash-mergée dans sa base. La PR du bas a pour base la branche racine de la pile (`<racine>`),
qui n'est pas forcément `main` (par exemple `develop`).

On travaille depuis la branche du sommet, on committe chaque fix en `fixup!` du commit de la PR
concernée, puis un seul rebase replace chaque fix dans sa PR et déplace toutes les branches de la
pile (`--update-refs`).

### P1. Cartographier la pile et vérifier l'état de départ

- `git fetch origin`, puis lister la pile de bas en haut : pour chaque PR, numéro, branche,
  base, état (`gh pr view --json number,headRefName,baseRefName,state`). La base de la PR du bas
  est `<racine>`.
- Si la PR du bas a été squash-mergée mais que les branches au-dessus contiennent encore ses
  commits, le signaler et passer par **P7** avant tout le reste.
- Pour chaque branche, comparer `git rev-parse <br>` et `git rev-parse origin/<br>`. Si elles
  diffèrent, s'arrêter et demander à l'utilisateur : la branche distante peut contenir un commit
  absent en local (par exemple une suggestion acceptée via « Commit suggestion » sur GitHub)
  qu'un push forcé effacerait.
- Noter le SHA de `origin/<br>` pour chaque branche : il servira de bail pour le push (P6).
- `git status` doit être propre (les fichiers non suivis ne gênent pas). Sinon, demander à
  l'utilisateur quoi faire.
- `git --version` doit être ≥ 2.38 (option `--update-refs`).
- Montrer la pile à l'utilisateur avec `git log --oneline --decorate <base>..<branche du sommet>`,
  où `<base>` vaut `$(git merge-base origin/<racine> <branche du sommet>)`.

### P2. Appliquer les fix sous forme de commits fixup

- Se placer sur la branche du sommet de la pile.
- Pour chaque commentaire (étapes 4 à 7), committer avec
  `git commit --fixup=<branche de la PR commentée>`. La branche pointe sur le dernier commit de
  la PR : le fix s'applique au code final de la PR et ne peut pas entrer en conflit avec un
  commit ultérieur de la même PR.
- Le code vu depuis le sommet inclut les PR du dessus. Si le fix touche des lignes qu'une PR
  plus haute modifie aussi, le signaler : le rebase s'arrêtera probablement sur un conflit à cet
  endroit. Écrire le fix contre le code de la PR commentée (`git show <branche>:<fichier>`), pas
  contre celui du sommet.
- Ne pas amender un commit fixup déjà créé s'il n'est pas `HEAD` : créer un nouveau
  `--fixup=<branche>`, l'autosquash les regroupe.

### P3. Revue des fix par l'utilisateur — arrêt obligatoire

S'arrêter et demander à l'utilisateur de relire les fix avant tout rebase. Lui montrer :

- `git log --oneline <base>..HEAD` et, pour chaque commit `fixup!`, la PR (branche et numéro)
  dans laquelle il sera replacé, et les commentaires qu'il traite ;
- la todo list attendue, construite à partir de `git log --reverse --format='%h %s' <base>..HEAD`
  en plaçant chaque `fixup` sous le dernier commit de sa PR, juste avant l'`update-ref` de la
  branche ;
- comment relire les fix : `git show <sha>` ou `git diff <commit avant les fixup>..HEAD`.

Attendre l'accord explicite. Si l'utilisateur demande des modifications, les faire en nouveaux
commits `fixup!` et revenir à cette étape.

### P4. Rebase autosquash — demander l'accord

Proposer, sans les exécuter, les commandes suivantes, et attendre l'accord explicite :

```bash
BASE=$(git merge-base origin/<racine> HEAD)
for br in <br1> <br2> <br3>; do git branch -f backup/$br $br; done
GIT_SEQUENCE_EDITOR=: git rebase -i --autosquash --update-refs "$BASE"
```

- Rebaser sur `$BASE` et non sur `origin/<racine>` : la pile reste sur sa base actuelle et seuls
  les fixup bougent, sans tirer les nouveaux commits de `<racine>` (ce qui causerait des conflits
  sans rapport avec la review).
- Si `git log --merges $BASE..HEAD` n'est pas vide, le rebase aplatirait ces merge commits.
  Prendre alors pour `$BASE` la branche de la PR située juste sous la plus basse PR commentée.
- Passer `--update-refs` explicitement, ne pas modifier la config git de l'utilisateur.
- Les branches `backup/<br>` permettent de revenir en arrière. Expliquer le retour arrière à
  l'utilisateur au moment de demander l'accord :
  - pendant le rebase : `git rebase --abort` ;
  - après : `git checkout <sommet> && git reset --hard backup/<sommet>`, puis
    `git branch -f <br> backup/<br>` pour chaque autre branche.
- En cas de conflit : s'arrêter, montrer le conflit, proposer une résolution et attendre
  l'accord de l'utilisateur avant de la faire et de lancer `git rebase --continue`. Ne jamais
  lancer `git rebase --skip`.

### P5. Vérifier le résultat du rebase

- `git diff backup/<sommet> <sommet>` doit être vide : l'autosquash ne fait que déplacer les
  fix, le code final du sommet est identique. Sinon, s'arrêter et le signaler.
- `git log --oneline --decorate $BASE..<sommet>` ne doit plus contenir de commit `fixup!`, et
  chaque branche doit pointer sur le dernier commit de sa PR.
- `git range-diff $BASE backup/<br> <br>` pour chaque branche : seuls les commits des PR
  commentées (et ceux au-dessus, réécrits sans changement de contenu) doivent différer.
- Montrer ces vérifications à l'utilisateur.

### P6. Push — demander l'accord

Proposer la commande, sans l'exécuter, avec un bail explicite sur le SHA noté en P1 pour chaque
branche, et attendre l'accord explicite :

```bash
git push origin \
  --force-with-lease=<br1>:<sha origin/br1 noté en P1> \
  --force-with-lease=<br2>:<sha origin/br2 noté en P1> \
  <br1> <br2>
```

Le bail explicite refuse le push si la branche distante a bougé depuis P1, même si un `fetch` a
eu lieu entre-temps. Ne pousser que les branches qui ont changé. Si le push est refusé,
s'arrêter et demander.

Après le push, préparer les réponses GitHub (étape 8) en référençant le commit de la PR qui a
absorbé le fix. Proposer à l'utilisateur de supprimer les branches `backup/*` (accord requis).

### P7. Après le squash-merge d'une PR du bas de la pile

Un squash-merge crée un nouveau commit sur `<racine>` : les commits de la PR mergée restent dans
les branches du dessus et apparaîtraient dans la PR suivante. Pour les retirer :

1. `git fetch origin`, vérifier que la PR est bien `MERGED` et que la branche locale de la PR
   mergée pointe toujours sur son dernier commit (c'est le point de coupe). Si elle a été
   supprimée, retrouver le SHA via `git reflog` ou la liste des commits de la PR mergée, et le
   faire confirmer par l'utilisateur.
2. Proposer, sans les exécuter, et attendre l'accord explicite :
   ```bash
   for br in <branches restantes>; do git branch -f backup/$br $br; done
   git checkout <sommet>
   git rebase --onto origin/<racine> <branche mergée> --update-refs
   ```
   Même retour arrière et même gestion des conflits qu'en P4.
3. Vérifier : `git log --oneline --decorate origin/<racine>..<sommet>` ne contient plus que les
   commits des PR restantes.
4. Push des branches restantes : comme en P6, accord requis.
5. Proposer (accord requis pour chacune) : supprimer la branche locale mergée
   (`git branch -D <branche mergée>`), et, si GitHub ne l'a pas fait seul, changer la base de
   la PR suivante vers `<racine>` (`gh pr edit <PR> --base <racine>`).
