---
name: review-commits-artifact
description: >
  Publie un artifact HTML pour relire un par un les commits d'une branche (git log <base>..HEAD) :
  pour chaque commit, ce qui change et pourquoi, un diagramme du flot touché et le diff annoté. Utiliser
  quand l'utilisateur demande une page ou un artifact de revue des commits, ou à la fin du skill
  process-ticket en mode commits.
---

## Ce que produit le skill

Une page avec :

- un en-tête : package et branche de base (eyebrow), titre, deux ou trois phrases de contexte ;
- une barre de progression « n/N commits vus » ;
- un **dropdown par commit**, dans l'ordre chronologique. L'en-tête du commit (hash, message, case « Vu »)
  reste collé en haut de l'écran pendant la lecture de son diff. La case « Vu » replie et grise le commit,
  puis ramène la page au début de ce commit si on l'avait dépassé : le commit suivant est alors juste dessous. Le choix reste dans le `localStorage` du navigateur du lecteur (clé `seen:<sha>`) : il survit à un
  rechargement et à une republication, il n'est pas partagé avec les autres lecteurs ;
- dans chaque commit : un texte court (ce qui change, pourquoi, quelle partie de la spécification), puis un
  **diagramme état-transition** du flot d'exécution : les boîtes sont les données ou états (jeu OOT,
  `thresholds.json`, alerte…), les flèches sont le code qui les transforme. Des bandes de phase séparent les
  moments d'exécution (training manuel, production hebdomadaire…). Le flot commence avant le premier code touché
  et finit après le dernier, pour montrer d'où viennent les données et où va le résultat. Les flèches touchées
  par le commit sont en couleur d'accent et portent leurs changements sous forme de boutons. Un clic sur un
  changement ouvre le fichier et fait défiler jusqu'à la ligne, qui clignote. La ligne visée porte un bouton
  « ↑ schéma » qui ramène à son changement dans le diagramme (la flèche clignote). L'en-tête collant du commit
  porte un autre bouton, toujours visible, qui ramène au début du diagramme.
  Puis un bloc
  repliable par fichier avec `+N −M`. `uv.lock` et `requirements.txt` sont repliés par défaut ;
- des **marqueurs de ligne** dans la gouttière du diff. Une ligne peut en porter plusieurs. Le survol (ou le
  focus clavier, ou le tap) ouvre une bulle : le type en titre, une phrase, et pour les remplacements un
  **tableau Avant / Après**. Trois niveaux, du plus voyant au plus discret :

  | Niveau | Rendu | Types (glyphe) |
  |---|---|---|
  | À relire en priorité | rond plein coloré + liseré rouge à gauche de la ligne | Changement de comportement (!), Nouveau code (+), Changement de signature (ƒ) |
  | À vérifier | rond contouré coloré + liseré ambre | Explication (i), Remplacement d'implémentation (↻), Changement de valeur (≠), Paramétrage (⚙), Extraction de variable (⤴) |
  | Secondaire | petit carré gris en pointillé | Substitution seule (⇄), Code mort retiré (∅), Déplacement (↕), Reformatage (¶), Import (⇲) |

  Une légende groupée par niveau est sous la barre de progression ;
- des **barres de span** à gauche de la gouttière : une annotation qui couvre plusieurs lignes consécutives
  (étapes successives d'une même idée, corps d'une fonction, bloc supprimé) dessine une barre verticale de la
  couleur de son type sur toutes ces lignes. Le survol de la barre, ou du marqueur de sa première ligne,
  ouvre la bulle et met toute la barre en évidence. Les spans qui se chevauchent prennent des colonnes
  différentes ;
- des **encadrés de changement** discrets (fond très léger, contour fin), colorés par **groupe sémantique**.
  L'agent (pas le script) regroupe les avant/après d'un commit par intention, à travers toutes les lignes :
  par exemple « Noms : semaine → période » réunit `weeks → periods`, `w → p`, `week_data → period_data`…
  Chaque groupe a une couleur fixe dans tout le commit (palette de 6, `--chg-0` à `--chg-5`). La liste des
  groupes, avec leur pastille, est sous le texte du commit. Sur chaque paire de lignes modifiées, le script
  cherche chaque avant dans l'ancienne ligne et chaque après dans la nouvelle (mots entiers) et les encadre
  de la couleur du groupe. Dans la bulle, chaque ligne du tableau Avant / Après a la pastille de son groupe.
  Ce qui change mais n'est dans aucun groupe reçoit un encadré gris neutre, seulement si le changement est
  localisé (au plus 60 % de la ligne, `MAX_LOCALIZED_CHANGE`). Les encadrés sont posés après la coloration
  syntaxique ;
- une **coloration syntaxique** des lignes de diff : highlight.js (cdnjs, version fixée) colore le code de
  chaque ligne selon l'extension du fichier, par-dessus le fond vert/rouge des ajouts/suppressions. Les
  couleurs sont des tokens CSS, lisibles en thème clair et sombre.

## Fichiers

- `build_review.py` : lit `git log --reverse <base>..HEAD` et `git show` de chaque commit, puis remplit
  `template.html`. Ne pas réécrire ce code dans la conversation : l'appeler.
- `template.html` : la page (styles, tokens de thème, script « Vu » et coloration). Les variables sont
  `{{title}}`, `{{eyebrow}}`, `{{heading}}`, `{{intro}}`, `{{legend}}`, `{{commits}}`. Les types de marqueurs,
  leurs glyphes et leurs niveaux sont dans `KINDS` de `build_review.py`.

## Étapes

1. Lister les commits : `git log --reverse --format='%h %s' <base>..HEAD`. La base est la branche d'où part
   la branche de travail (ex. `main`, `develop`).
2. Écrire un fichier JSON de notes dans le scratchpad :

   ```json
   {
     "title": "Revue <ticket>",
     "eyebrow": "<package> · <base>",
     "heading": "<ce que la branche livre, une ligne>",
     "intro": "<p>N commits sur <code>branche</code>, base <code>base</code>. …</p>",
     "commits": { "<sha court>": "<p>…</p><p>…</p>" },
     "flows": {
       "<sha court>": [
         { "phase": "<moment d'exécution, HTML>" },
         { "state": "<donnée ou état, HTML>", "detail": "<optionnel>" },
         { "transition": "<code qui transforme>", "detail": "<optionnel>",
           "changes": [{ "label": "<le changement, quelques mots>", "kind": "behavior", "file": "<fichier>", "match": "<extrait exact de la ligne>" }] }
       ]
     },
     "groups": {
       "<sha court>": [
         { "label": "<intention, quelques mots>", "swaps": [["avant", "après"], ["", "ajout"], ["retrait", ""]] }
       ]
     },
     "reasons": {
       "<sha court>": [
         { "kind": "substitution", "file": "<optionnel>", "match": "<optionnel>", "swap": ["avant", "après"], "cause": "<Afin de …, nous devons …>", "text": "<donc …>" }
       ]
     },
     "annotations": {
       "<sha court>": [
         { "file": "<nom de fichier ou chemin>", "match": "<extrait exact de la ligne>", "cause": "<Afin de …, nous devons …>", "text": "<donc …>" },
         { "file": "<…>", "match": "<…>", "consequence": "<Nous avons <fait> <ceci>>", "text": "<donc …>", "block": true }
       ]
     }
   }
   ```

   **Détection automatique** (pas d'annotation à écrire pour ces types) :
   - le script associe chaque ligne ajoutée d'un bloc modifié à la ligne supprimée la plus proche (ressemblance
     des tokens ≥ 0,6, `MIN_PAIR_SIMILARITY`), puis classe chaque segment qui diffère :
     nom → nom ou nom de colonne → nom de colonne = **substitution** ; valeur littérale ↔ nom, ou chaîne →
     f-string avec `{…}` = **paramétrage** ; valeur → valeur = **changement de valeur** ; expression → variable
     affectée plus haut dans le diff = **extraction de variable**. La ligne n'a ces marqueurs que si tous ses
     segments sont classés. Un `x = expr` devenu `expr` avec `x` retiré = **code mort retiré** ;
   - `def` associé à un `def` du même nom ou proche = **changement de signature** (la bulle donne l'ancienne
     signature) ;
   - mêmes tokens, autre mise en forme (ligne ou bloc) = **reformatage** ;
   - ligne identique retirée à un endroit et ajoutée à un autre (au moins 8 caractères) = **déplacement**, une
     fois par bloc ;
   - lignes ajoutées sans équivalent supprimé = **nouveau code**, une fois par bloc ; un nouveau fichier a un
     seul marqueur, sur sa première ligne ; un bloc fait seulement d'imports = **import**. Ces marqueurs ne
     couvrent pas les autres paragraphes du bloc ou du fichier : voir « Couverture exhaustive ».

   **Une bulle = une cause ou une conséquence, donc une explication.** Chaque annotation et chaque raison
   porte un champ `cause` **ou** un champ `consequence`, plus le champ `text`. La bulle les affiche en deux
   sections titrées « Objectif » (pour `cause`) ou « Origine » (pour `consequence`), puis « Donc ». Lus à la suite, ils forment une phrase.

   - `cause` : le raisonnement **local** qui rend cet élément nécessaire, sous la forme « Afin de <but>, nous
     devons <besoin> ». Le but est celui de l'élément annoté (cette fonction, cette boucle, cette condition, ce
     paragraphe), pas l'objectif général du commit. Ex. pour `_read_versions` : « Afin de récupérer le modèle,
     nous devons connaître sa version » → Donc « ce code lit les versions dans SSM ; un chemin inattendu
     arrête le script ».
   - `consequence` : le changement d'origine, ailleurs dans le diff, sous la forme « Nous avons <créé /
     modifié / supprimé / déplacé / renommé / importé…> <ceci> ». Nommer l'élément et son fichier. Ex. :
     « Nous avons importé `model_prefix` dans `train.py` » → Donc « le paramètre `model_prefix` devient
     `s3_prefix`, car pylint refuse un nom qui masque la fonction importée ».
   - `text` : ce que l'élément fait, ou ce qu'il a fallu faire, à cause de la prémisse. Une phrase avec un
     sujet, qui commence en minuscule pour suivre « donc ».

   **Précision sur un fichier complet** : dans un nouveau fichier, chaque fonction, boucle, condition,
   constante ou paragraphe a sa propre cause. Ne pas répéter sur tout le fichier la cause qui justifie le
   fichier (« Afin de partager la synchronisation entre deux modèles ») : elle va sur la ligne du fichier, ou
   sur la fonction principale. Chaque autre élément dit pourquoi lui existe :
   - une fonction : le but qu'elle sert et le besoin qui l'impose (« Afin de mettre à jour une annexe sans
     toucher au texte écrit à la main, nous devons réécrire seulement le contenu entre deux marqueurs ») ;
   - une boucle : pourquoi il faut parcourir (« Afin de ne manquer aucune figure, nous devons lire toutes les
     clés, même au-delà de 1000 ») ;
   - une condition : le cas qu'elle écarte (« Afin qu'un seul script réécrive une figure, nous devons refuser
     deux origines pour le même fichier »).

   Une même cause peut revenir mot pour mot sur des éléments qui ont vraiment la même raison (deux scripts
   symétriques). Pas de cause vague (« Afin d'améliorer le code ») ni de conséquence sans origine nommée.

   **Groupes sémantiques** (`groups`) : lire le diff du commit et réunir les avant/après qui ont la même
   intention, même s'ils sont sur des lignes ou des fichiers différents. `label` dit l'intention en quelques
   mots (« Valeurs fixes de la semaine → attributs de la période »), pas la mécanique. Un `swap` est un texte
   exact de l'ancienne ligne et un texte exact de la nouvelle ; `""` d'un côté pour un pur ajout ou un pur
   retrait (`["bar_ = ", ""]`). Un swap peut couvrir une expression entière
   (`["_CONTENT_TYPES[pathlib.PurePath(name).suffix]", "mimetypes.guess_type(name)[0]"]`) : c'est souvent plus
   juste que les fragments du diff automatique. Le script écrit sur stderr chaque segment encadré en gris
   (sans groupe) : ajouter le swap à un groupe, ou le laisser gris si c'est de la ponctuation.

   **Raisons des marqueurs automatiques** (`reasons`) : le script ne peut pas deviner le pourquoi. Pour chaque
   commit, une liste de raisons remplace le texte des marqueurs automatiques. Une raison s'applique à tous les
   marqueurs de son `kind`, filtrés au besoin par `file`, `match` (extrait de ligne) ou `swap` ; la première
   raison qui correspond gagne, donc mettre les plus précises d'abord. Une raison suit la règle « cause ou
   conséquence, donc explication » ci-dessus. Quand les lignes d'un même type n'ont pas la même cause ou le même usage, écrire
   une raison par `file` ou par `match` plutôt qu'une raison générale. Une raison couvre souvent tout un
   type dans un fichier (« La fonction sert pour toute période : ses noms ne disent plus semaine »).
   `import` et `reformat` ont une raison générique par défaut. Le script écrit sur stderr chaque marqueur
   automatique sans raison : en ajouter une, puis relancer jusqu'à ne plus avoir de message.

   **Diagramme état-transition** (`flows`, obligatoire pour chaque commit) : la vue d'ensemble avant le diff.
   Alterner `state` (une donnée : fichier, table, objet en mémoire, résultat) et `transition` (le code qui passe
   d'un état au suivant : script, fonction, lambda). Commencer à la source des données et finir au résultat vu
   par l'utilisateur ou l'aval (fichier publié, alerte, sous-ticket suivant), même si ces étapes ne changent pas.
   Une `phase` ouvre une bande pour chaque moment d'exécution distinct. Seules les transitions portent des
   `changes` ; chacun vise une ligne du diff par `file` et `match`, comme une annotation (d'abord parmi les
   lignes ajoutées ou supprimées). `kind` colore le bouton avec les couleurs des marqueurs (`behavior`, `new`,
   `signature`, `value`, `info`…). Le script écrit sur stderr chaque changement sans ligne trouvée : corriger le
   `match` puis relancer.

   **Annotations manuelles** : `kind` vaut `behavior`, `implementation`, `info` (défaut), ou un type
   automatique pour corriger un cas que le script ne voit pas. Une annotation peut porter `"swaps": [["avant", "après"], …]` :
   la bulle les affiche en tableau. Une annotation manuelle remplace le marqueur
   automatique du même type sur la même ligne, et garde son tableau Avant / Après. Mettre `behavior` sur
   chaque ligne qui change ce que le code fait : c'est le marqueur le plus voyant, réservé à ce que le
   relecteur doit vérifier en premier.

   **Couverture exhaustive** : chaque ligne ajoutée ou supprimée (non vide) est couverte. Une ligne est
   couverte si elle porte un marqueur, si elle est dans un span, ou si elle est associée à une ligne marquée
   (remplacement, reformatage). Le script écrit sur stderr chaque suite de lignes non couvertes
   (`N line(s) without marker from …`), sauf dans `uv.lock` et `requirements.txt`.

   En plus, chaque **nouvelle fonction, classe, boucle ou condition** (Python : `def`, `class`, `for`,
   `while`, `if`, `elif`, `else`, `try`, `except`, `finally`, `match`, `case` ; shell : `if`, `for`, `while`,
   fonctions) porte son propre marqueur sur sa ligne, même à l'intérieur d'un span ou d'une nouvelle fonction.
   Le script écrit sur stderr chaque structure sans marqueur (`no marker on new function/loop/condition …`).
   - fonction ou classe : ce qu'elle fait, qui l'appelle, pourquoi elle existe ;
   - boucle : ce qu'elle parcourt et pourquoi ;
   - condition, `try` / `except` : le cas traité et ce qui arrive dans ce cas (arrêt, saut, repli).

   Relancer le script jusqu'à ne plus avoir de message.

   **Spans** : une annotation peut couvrir plusieurs lignes consécutives qui servent la même idée (les étapes
   d'un calcul, le corps d'une fonction, une section de doc, un bloc supprimé). Deux formes :
   - `"block": true` : du `match` jusqu'à la fin du paragraphe de changement (les lignes ajoutées non vides et
     les lignes supprimées qui suivent ; une ligne de contexte ou une ligne vide ajoutée l'arrête) ;
   - `"to": "<extrait de la dernière ligne>"` : du `match` jusqu'à la première ligne qui suit et contient cet
     extrait, lignes de contexte comprises.

   Un span ne remplace pas le marqueur propre d'une fonction, d'une boucle ou d'une condition qu'il contient.
   Ne pas couvrir d'un seul span des lignes qui ont des causes différentes : couper en plusieurs spans.

   **Annotations** (`text` en texte brut, pas de HTML) : une par ligne ou par span que les marqueurs
   automatiques ne couvrent pas, une par fonction, boucle ou condition ajoutée, et une sur chaque ligne dont l'intention ne se voit pas dans le code (valeur
   choisie exprès, défaut d'un paramètre, effet de bord sur une autre partie du flux, cas limite, ligne
   provisoire qu'un commit suivant remplace). Pas d'annotation qui paraphrase la ligne. Une phrase
   courte (ASD-STE100), deux au plus, avec sa `cause` ou sa `consequence`, selon la règle ci-dessus. Pas d'avant/après en ligne dans `text` (« X au lieu de Y », « X → Y ») : le
   mettre dans `swaps`. `file` correspond au nom de fichier entier (`companies.py` ne correspond pas à
   `test_companies.py`), ou à la fin de son chemin (`pkg_a/dataset.py`) quand deux fichiers ont le même nom.
   `match` vise la première ligne qui le contient, d'abord parmi les lignes ajoutées ou supprimées. Avec
   `"all": true`, l'annotation vise toutes les lignes ajoutées ou supprimées qui contiennent `match` : utile
   pour un même changement répété (un marqueur ajouté sur 60 lignes). Le script écrit sur stderr chaque
   annotation sans ligne trouvée : corriger le `match` puis relancer.

   Les valeurs sont du HTML. Pour chaque commit : deux à quatre phrases courtes en français (ASD-STE100),
   qui disent ce qui change, pourquoi, et quelle partie de la section `## Spécification` du ticket le commit
   couvre. Les noms de code vont dans `<code>`. Les clés de `commits` sont les sha courts de l'étape 1.
3. Générer la page depuis la racine du repo. `<skill_dir>` est le dossier qui contient ce
   `SKILL.md` (ex. `~/.claude/skills/review-commits-artifact` après une installation globale) :

   ```bash
   python3 <skill_dir>/build_review.py \
     --base <base> --notes <scratchpad>/<ticket>-notes.json --output <scratchpad>/<ticket>-review.html
   ```

4. Charger le skill `artifact-design` (contrat de page), puis publier le fichier avec l'outil `Artifact`
   (`icon: "code"`, une phrase de `description`). Pour une mise à jour (nouveaux commits), régénérer le même
   fichier et republier le même chemin : l'URL et les cases « Vu » restent.
5. Donner le lien à l'utilisateur.

## Règles

- Un commit sans note s'affiche quand même, mais sans texte : écrire une note pour chaque commit.
- Ne pas modifier `template.html` pour un seul ticket. Une amélioration qui sert à toutes les revues va dans
  le template.
- La page est privée par défaut. Si elle est destinée à un relecteur, dire à l'utilisateur de la partager
  depuis le menu Share.
