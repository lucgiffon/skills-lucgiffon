---
name: review-pr
description: >
  Relit une PR GitHub contre les règles de code et le périmètre de son ticket (GitHub Issues,
  Linear, Jira…), vérifie les constats en les reproduisant, rend un rapport classé bloquant /
  à corriger / notes, puis spécifie les corrections avec alspec. Utiliser quand l'utilisateur
  demande de reviewer une PR (ex : "fais une revue de la PR 34", "relis la PR #22 avant merge").
---

## Variables

**Requises — demander à l'utilisateur si manquantes :**
- `PR_NUMBER` ou `PR_URL` — la pull request à relire

**Optionnelles :**
- `TICKET_ID` — ticket de référence pour le périmètre (ex : `#123`, `ABC-123`). Si absent :
  le déduire de la PR (issue liée, `Closes #123`) ou de son nom de branche
  (`feature/123-...` → `#123`, `feature/abc-123-...` → `ABC-123`), sinon demander.
- `POST` — si l'utilisateur demande explicitement de publier la revue sur GitHub. Défaut : non.

## Règles de code

Les règles de code sont dans le skill `code-style`. Le charger au début de chaque revue et
s'en servir comme liste de contrôle, taille de PR comprise (une PR de plus de 300 lignes de
vrai code est une trouvaille : le ticket aurait dû être découpé en sous-tickets). Les
conventions écrites dans la doc du dépôt priment en cas de conflit.

## Mode

Travailler en mode **ponytail**. La revue chasse deux choses à parts égales : ce qui est cassé,
et ce qui n'aurait pas dû être écrit. Abstraction spéculative, indirection à une seule
implémentation, config pour une valeur qui ne change jamais, dépendance ajoutée pour ce que la
stdlib fait — tout ça est une trouvaille au même titre qu'un bug.

## Étapes

1. **Documentation** : lire la documentation du dépôt : `AGENTS.md` ou `CLAUDE.md`, puis les
   documents qu'ils désignent (architecture, style de code, outillage). Si le dépôt fournit
   un `docmap`, le lancer depuis la racine pour les trouver.
   Lire aussi la doc du package ou du module touché. C'est la référence pour juger
   « conventions du repo ».

2. **Règles de code** — charger le skill `code-style`.

3. **Périmètre** — lire `TICKET_ID` en entier avec le gestionnaire de tickets (GitHub :
   `gh issue view`, sous-issues et parent via `gh api …/sub_issues`), puis son parent et ses sous-tickets/siblings.
   Le ticket dit ce qui est attendu de cette PR ; le parent dit ce qui viendra plus tard. Un
   manque qui appartient à un autre sous-ticket n'est pas une trouvaille — le dire une fois et
   passer. Un point listé dans les actions du ticket et absent du diff, si.
   - **Spec alspec** — depuis la racine du dépôt, lancer `npx -y alignfirst ticket <TICKET_ID>` et
     lire le dernier `*-spec.md` du TICKET_DIR, plus les `*.summary.md` des plans exécutés.
     La spec est la référence du périmètre : elle est plus précise que le ticket (signatures,
     contrats, tests attendus, hors périmètre). Construire le tableau d'alignement section par
     section de la spec. Un écart entre le diff et la spec est une trouvaille. Une décision
     écrite dans la spec ou dans un summary n'est pas une trouvaille, sauf si elle est fausse :
     dans ce cas, citer la décision et montrer ce qui casse.
   - Pas de TICKET_DIR ou pas de spec : le dire dans le rapport et se baser sur le ticket seul.

4. **Figer la tête de la PR** — `gh pr view <N> --json headRefOid` puis lire les fichiers à ce
   SHA (`git show <SHA>:<path>`). Ne jamais relire le working tree : il porte souvent le travail
   du ticket suivant et ferait reviewer du code qui n'est pas dans la PR.

5. **Lire le diff en entier** — code, tests, sandbox, boilerplate, doc. Séparer les lignes de
   « vrai » code Python du bruit généré (`uv.lock`, `requirements.txt`) avant de juger la taille
   de la PR. Regarder ce que les `requirements.txt` régénérés révèlent : une dépendance qui se
   propage dans un lambda est un changement fonctionnel, pas du bruit.
   Si la PR crée un package ou touche ses fichiers non-Python (`pyproject.toml`, `Dockerfile`,
   config CI, scripts de déploiement…), les comparer à ceux d'un package similaire du dépôt (ou
   invoquer le skill de revue du boilerplate du dépôt s'il en a un) et reporter les déviations
   non justifiées dans le rapport.

6. **Lire autour du diff** — les modules voisins du même package, ce que la PR consomme, ce qui
   la consommera. La plupart des vraies trouvailles sont des incohérences entre le code ajouté
   et du code déjà là, pas des fautes visibles dans le diff seul.

7. **Vérifier que la doc suit** — la PR change-t-elle ce qu'un package fait, expose ou consomme ?
   Alors `docs/` doit bouger avec : la ligne du package dans le catalogue des packages s'il existe,
   la `description` de son `pyproject.toml` (ou équivalent), et le document de doc concerné si la PR instaure un standard ou change
   l'accès aux données. Une lib qui gagne une responsabilité dont son propre catalogue ne parle pas
   est une trouvaille, pas un détail — c'est le premier endroit où quelqu'un ira chercher.

8. **Vérifier avant d'affirmer** — pour chaque constat non trivial, écrire le bout de code
   minimal qui le déclenche et l'exécuter (`git worktree add --detach <SHA>` dans le scratchpad,
   `uv sync --extra dev`, `uv run python -c ...`). Un constat qu'on n'arrive pas à reproduire se
   dégrade en question, ou disparaît. Lancer aussi la suite de tests du package et
   `gh pr checks <N>` : ce que la CI couvre déjà n'est pas à relever.
   Nettoyer le worktree à la fin (`git worktree remove --force`).

9. **Rapport** — trois sections, plus un tableau d'alignement à la spec alspec (au ticket à défaut) et une section de
   points forts :
   - **Bloquant** — résultat faux rendu en silence, perte de données, sécurité, action du
     ticket manquante. Chaque entrée : `fichier:ligne`, ce qui casse, la sortie reproduite, le
     fix le plus court.
   - **À corriger** — duplication de source de vérité, piège de maintenance, déviation de
     convention.
   - **Notes** — doc à mettre à jour, décision de conception à trancher, question de périmètre.

   Une trouvaille = une ligne de problème + le fix. Pas de paragraphe qui plaide. Citer le
   fichier et la ligne, toujours. Ce qui est bien fait est dit aussi, brièvement et
   concrètement — pas de compliment générique.

10. **Ne rien poster sans permission** — publier la revue sur GitHub est une action visible par
    d'autres. Rendre le rapport dans la conversation, montrer le texte exact, et demander avant
    de poster, même si `POST` a été demandé au départ.

11. **Résumé final** — rappeler ce qui a été exécuté pendant la revue (tests, reproductions) et
    ce qui ne l'a pas été, pour que l'utilisateur sache ce qui reste à vérifier avant merge.

12. **Planifier les corrections avec alspec** — après le rapport, appliquer le protocole du
    skill `alspec` sur `TICKET_ID` pour spécifier les changements à faire. Le skill n'est pas
    invocable par l'agent (`disable-model-invocation`) : lancer `npx -y alignfirst guide spec`
    depuis la racine du dépôt et le suivre. Le rapport de revue tient lieu de phase d'investigation ;
    chaque trouvaille retenue devient un sujet de la phase de discussion, avec le fix proposé
    comme recommandation. Les entrées de la section **Notes** deviennent aussi des sujets : pour
    chacune, recommander de la traiter dans la PR, de la reporter sur un autre ticket (le nommer)
    ou de ne rien faire, et laisser l'utilisateur trancher. Le protocole impose un nouveau cycle : la spec de revue ne remplace pas
    la spec existante. Ne rien corriger dans le code à cette étape.

13. **Proposer des bonnes pratiques pour la doc** — à la fin de la discussion alspec, relire les
    réponses de l'utilisateur aux sujets proposés et chercher les bonnes pratiques générales
    qu'on peut en déduire : une règle que l'utilisateur applique à une trouvaille et qui vaut
    pour tout le dépôt. Écarter celles déjà écrites dans `docs/`. Pour chaque pratique retenue,
    proposer à l'utilisateur un résumé : la règle en une phrase, les réponses dont elle vient, et
    le document `docs/` où l'ajouter. Ne rien écrire dans `docs/` sans l'accord de l'utilisateur.
