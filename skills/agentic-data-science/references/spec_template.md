# [<projet>] <sujet> : recherche itérative par hypothèses

Suggested commit message: `sandbox: <sujet court>, version <v>`

Required skills: `sandbox-analysis`

## Objectif

<Phrase de sujet validée au cadrage : prédire X pour Y, usage, décision.>
Cible : `<colonne>` (<unité, source de vérité>).
Métrique de décision : <métrique, ex. ALE médiane `|log(pred) - log(cible)|`>, sur le jeu de validation.
Succès : <seuil chiffré ou comparaison au benchmark>.

## Découpage temporel (date de valeur = `<colonne date>`)

| jeu | `<colonne date>` | rôle |
|---|---|---|
| entraînement | < <date> | apprentissage, toutes sources |
| validation | <période> | accepte ou rejette une hypothèse |
| test | <période> | mesure informative, jamais utilisée pour décider |

- Lignes après <date> : exclues partout.
- Validation et test : aucun filtre sur la cible ni sur les features.
- Toute feature historique n'utilise que des données dont la date est strictement antérieure à la date de valeur
  et qui étaient publiées à cette date.

## Règle de décision

Gain = métrique val de la référence − celle de l'hypothèse ; IC95 par bootstrap apparié (1000 tirages, graine
fixe).

| IC95 du gain | modèle vs référence | verdict |
|---|---|---|
| > 0 | quelconque | VALIDÉE |
| contient 0, gain ponctuel ≥ 0 | plus simple | VALIDÉE (simplification) |
| contient 0, gain ponctuel < 0 | quelconque | rejetée |
| contient 0 | identique ou plus complexe | rejetée |
| < 0 | quelconque | rejetée |

- Complexité (ordre de préférence) : moins de features, moins de sous-modèles, famille plus simple.
- Correction : un défaut de reproductibilité ou de fuite dans la référence donne une version `CORRECTION` qui
  la remplace quel que soit son score. Tris de départage stables, clés explicites.
- Information, pas critère : `fit_s` (ajustement final), `pred_ms` (1000 lignes), durée de la recherche
  d'hyperparamètres dans le README.
- Budget : `train.py` complet de l'ordre de <durée> avec `OMP_NUM_THREADS=<n>`. Au-delà, justifier dans le README.
- Rapporté aussi : <métriques secondaires>, sur validation, test et sous-ensembles <pré-déclarés>.
- Critère d'arrêt : <budget total, ou nombre de tours sans validation>.

## Benchmark

<Colonnes du benchmark existant, gardées dans les parquets pour la comparaison uniquement, jamais comme features.>
`test.py` écrit `benchmark.csv` : pour chaque jeu et chaque référence externe, sa métrique et celle du modèle
sur les mêmes lignes.

## Hyperparamètres

- Paramètres propres à une feature : grille dans la version qui crée la feature.
- Hyperparamètres du modèle : grille réduite <axes> re-cherchée dans chaque version qui change les features ou
  le train ; grille complète <axes> sur les versions de réglage et sur le modèle final.
- Toujours sur une validation interne au train.

## Numérotation

`1` = baseline. Une hypothèse a pour numéro `<référence courante>.<k>`, où `k` = nombre d'hypothèses déjà
testées avec cette référence comme parent.

## Structure

```
<projet>/
  pyproject.toml, uv.lock, .python-version   environnement commun, versions figées
  SPEC.md                                    ce fichier
  JOURNAL.md                                 une ligne par version (réconcilié par l'orchestrateur)
  journal/<version>.md                       ligne écrite par chaque version
  _local/raw/<source>/                       données brutes communes, jamais dupliquées
  <version>/
    create_raw.py, preprocessing.py, train_*.py, train.py, test.py
    README.md                                hypothèse, raison, parent, protocole, résultat, sources
```

- Chaque version s'exécute seule, dans l'ordre ci-dessus.
- Les prédictions val / test de la référence sont conservées pour le bootstrap apparié.
- Graines fixes partout. Sorties console : métriques finales seulement.

## Données

- <Source principale : chemin, features autorisées.>
- <Sources complémentaires : chemin, accès, droits d'usage.>
- <Zones ou segments sans données connus.>
- Nouvelles sources : sources officielles en priorité ; le README donne l'URL exacte, la date de publication et
  chaque champ utilisé.

## Déroulement d'une version

1. Session neuve : relire `SPEC.md` et `JOURNAL.md` avant tout.
2. Copier la référence courante, changer `VERSION_DIR` et `REFERENCE_DIR`, faire une seule modification.
3. Exécuter la chaîne complète.
4. Écrire `<version>/README.md` (lecture en 10 secondes).
5. Écrire une ligne dans `journal/<version>.md` : version, parent, hypothèse, métrique val (test), métrique
   par référence externe, fit_s / pred_ms, verdict, remarque en une phrase.
6. Ne rien supprimer hors de son répertoire, ne pas commiter.

## Choix et parallélisme

- Priorité = gain attendu / coût. Jusqu'à <N> sœurs en parallèle (<RAM>, <cœurs>).
- Plusieurs sœurs validées : la meilleure devient la référence, les autres sont recombinées une par une.

## Pistes (non exhaustif)

- <Pistes pressenties au cadrage.>
- Combinaison de petits gains rejetés ; sélection de features (simplification).
- Remarques sur le protocole : README racine, section « Remarques protocole ».

## Contraintes

- Aucun poids ou seuil arbitraire : grille vérifiée ou référence citée.
- <Contraintes de modèle : latence, interprétabilité, bibliothèques, pas d'image ni de NLP.>
- Aucune écriture hors de `<répertoire>` (scratchpad toléré pour le temporaire).
- Code : pas de docstring, pas de commentaire, Python 3.11, ligne ≤ 120, type hints, cellules `# %%`,
  `BASE_DIR` absolu.
