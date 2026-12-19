---
name: agentic-data-science
description: >
  Conduit un projet de data science par hypothèses successives, avec des sous-agents et un cadre expérimental
  fixé à l'avance : cadrage approfondi du sujet et de la métrique, rédaction d'un SPEC.md validé, boucle
  « une version = une modification » jugée par bootstrap apparié sur une validation hors période, journal,
  puis rapport final publié en artefact (résumé stakeholders, courbe de performance, explications en hover,
  notes et critiques alimentées par les commentaires « note: »). Utiliser quand l'utilisateur demande de
  construire ou d'améliorer un modèle prédictif de façon itérative et autonome (« boucle de datascience »,
  « recherche par hypothèses », « agentic data science », AVM, scoring, prévision).
---

# Agentic data science

Le travail a quatre étapes. Ne pas passer à l'étape suivante sans validation explicite de l'utilisateur.

```
1. Cadrage        questions en plusieurs tours, jusqu'à ne plus avoir de point ouvert
2. SPEC.md        rédigé depuis references/spec_template.md, relu et validé
3. Boucle         baseline, puis hypothèses successives (orchestrateur + sous-agents)
4. Rapport        README final + artefact HTML, puis itération par commentaires
```

Le projet suit aussi le skill `sandbox-analysis` (structure uv, `_local/`, `.env`, `create_raw.py`, style).

---

## 1. Cadrage

Le but du cadrage : ne pas se tromper de sujet. Une erreur de cible, de métrique ou de découpage invalide
toute la boucle. Aller loin dans les questions, même si l'utilisateur semble pressé.

### Méthode

- Lire d'abord ce qui existe (données, code, docs, tickets cités) pour ne pas demander ce que le dépôt dit déjà.
- Poser les questions par tours avec `AskUserQuestion` (4 questions au plus par appel), un thème par tour.
  Proposer des options concrètes tirées des données, avec une option recommandée en premier.
- Après chaque tour, reformuler ce qui est acquis en 3 à 5 lignes et signaler les contradictions.
- Challenger les réponses : « cette cible représente-t-elle la valeur réelle ? », « cette donnée sera-t-elle
  disponible à la date de prédiction ? », « ce gain est-il mesurable avec cette taille de validation ? ».
- Finir par une phrase de sujet (« Prédire X pour Y, jugé par M sur Z ») et la faire valider.
- Arrêter quand chaque section du template de SPEC peut être remplie sans « à préciser ».

### Thèmes obligatoires

**A. Sujet et usage**
- Quel problème métier ? Qui utilise la prédiction, pour quelle décision ?
- Qu'est-ce qui existe aujourd'hui (fournisseurs, modèle en prod, règle métier) ? C'est le benchmark.
- Quel résultat serait un succès, en chiffres ? Quel résultat ferait abandonner ?
- Échéance, et public du rapport final (équipe data, stakeholders, client).

**B. Cible et population**
- Colonne cible exacte, unité, source de vérité. La vérité est-elle fiable (ex. : transaction réalisée ou
  seulement estimée) ? Qui peut le confirmer ?
- Unité d'observation, doublons, population incluse et exclue, segments d'intérêt (types, zones).
- Données de prod : leur usage pour entraîner est-il autorisé (contrat, RGPD, réglementation) ?

**C. Métrique**
- Métrique de décision, transformation (log, ratio), agrégation (médiane, moyenne, quantile).
- Pourquoi celle-ci : coût des erreurs, symétrie, robustesse aux extrêmes, comparabilité au benchmark.
- Métriques rapportées en plus, sous-ensembles pré-déclarés (une feature à effet ciblé ne sort jamais de
  l'IC95 global : il faut une métrique par sous-ensemble déclarée à l'avance).
- Besoin d'un intervalle ou d'une fourchette autour de la prédiction ?

**D. Données et conditions réelles d'utilisation**
- Date de valeur de chaque ligne. Découpage temporel train / validation / test et taille de chaque jeu.
- Règle de disponibilité : une feature n'utilise que des données antérieures à la date de valeur et publiées à
  cette date (calendrier de publication, millésimes des données ouvertes).
- Sources autorisées, accès, coûts. Colonnes interdites comme features (ex. : benchmark seulement).

**E. Protocole et contraintes**
- Baseline. Règle de décision (défaut : bootstrap apparié, 1000 tirages, voir template).
- Budget de calcul par version, parallélisme (RAM, cœurs), budget total ou critère d'arrêt.
- Contraintes de modèle : latence, interprétabilité, bibliothèques disponibles, pas d'image ou de NLP.
- Droits de l'agent : répertoire d'écriture, commits, suppression des `_local/` intermédiaires.

**F. Pistes**
- Pistes pressenties, sources déjà connues, hypothèses déjà écartées et pourquoi.

### Points à vérifier avant de valider le cadrage

- Puissance : estimer la demi-largeur de l'IC95 du gain avec la taille de validation. Si elle dépasse les gains
  attendus, proposer une validation plus longue ou glissante avant de commencer.
- Écart val / test : les deux fenêtres ont-elles la même population et le même marché ?
- Fuite : chaque source candidate a-t-elle une date de publication connue ?

---

## 2. SPEC.md

- Rédiger `SPEC.md` à la racine du projet depuis `references/spec_template.md`. Remplacer chaque `<...>`.
- Pas de constante arbitraire : chaque seuil est une grille vérifiée ou une référence citée.
- Présenter le SPEC, puis demander une validation explicite. Toute modification ultérieure du SPEC est
  annoncée à l'utilisateur et notée dans le journal.

---

## 3. Boucle par hypothèses

### Rôle de l'orchestrateur (la session principale)

1. Créer la structure, l'environnement commun et la baseline `1`. Mesurer le bruit de graine de la
   référence dès qu'un modèle stochastique entre (5 graines) : c'est le plancher des gains lisibles.
2. Choisir les hypothèses par gain attendu / coût. Lancer jusqu'à N sœurs en parallèle avec l'outil `Agent`,
   une session neuve par version. Le prompt donne : numéro de version, parent, hypothèse unique, et
   « relire SPEC.md et JOURNAL.md avant tout ».
3. Vérifier chaque retour dans les fichiers (`test.py`, `benchmark_*.csv`, README) avant de l'accepter. Un
   sous-agent peut se tromper avec assurance.
4. Réconcilier `journal/<version>.md` dans `JOURNAL.md`, appliquer la règle de décision, choisir la référence,
   nettoyer les `_local/` (garder les prédictions de la référence), commiter seulement si l'utilisateur l'a
   autorisé.
5. Noter les remarques sur le protocole dans le README racine (« Remarques protocole »).
6. S'arrêter au critère d'arrêt du SPEC ou après un plateau (plusieurs tours sans validation), puis passer au
   rapport.

### Règles tirées de l'expérience

- Une version = une modification, diff minimal avec le parent.
- Hyperparamètres : les paramètres propres à une feature (fenêtre, K, rayon) sont recherchés dans la version
  qui crée la feature. Les hyperparamètres du modèle sont re-réglés sur une grille réduite (ex. : lr ×
  feuilles × itérations avec `warm_start`) dans chaque version qui change les features ou le train. Sinon,
  l'hypothèse est jugée avec un réglage fait pour la référence, ce qui biaise vers le rejet. Recherche
  complète sur le modèle final.
- Tris de départage stables, à clés explicites. Un défaut de reproductibilité ou de fuite dans la référence
  donne une version `CORRECTION`.
- Données ouvertes millésimées : garder les millésimes antérieurs dans `_local/raw/<source>/` pour appliquer
  la règle de disponibilité sans perdre une partie du train.
- Petits gains rejetés mais réguliers : une version de combinaison explicite.
- Simplification : retirer une feature est validé si le gain ponctuel est ≥ 0 et l'IC95 contient 0.
- Référence choisie comme meilleure de plusieurs sœurs : son score val est optimiste (« winner's curse »).
  Le signaler dans les remarques protocole.
- Preprocessing inchangé : recopier les parquets du parent plutôt que tout recalculer en parallèle.

---

## 4. Rapport

### README final

Section « Rapport final » du README racine : modèle retenu, tableau val / test (baseline, modèle, benchmark),
chemin des versions validées, features, testé sans gain, limites, suggestions hors périmètre.

### Artefact

Charger les skills `artifact-design` et `artifact-diagramming`, puis publier une page avec l'outil `Artifact`.
`references/report_example.html` est la page sur laquelle un utilisateur a convergé (AVM résidentiel) :
reprendre sa structure, ses helpers SVG (`box`, `arrow`, `gs`, `svgTips`) et son style.

Ordre des sections :

1. **Titre** court et direct, avec le résultat chiffré (ex. : « AVM résidentiel : 12 % d'erreur en moins que
   le méta AVM »). Demander à l'utilisateur si le ton lui ressemble.
2. **Résumé stakeholders**, encadré, gros caractères, sans jargon, 4 puces : ce qui a été fait, résultat (les
   chiffres de la figure, sur quelles données), point d'attention (souligné, ⚠︎ rouge), prochaines étapes.
3. **KPI** (versions testées, validées, score test vs benchmark) et **courbe de performance** : score test de
   chaque version validée, lignes horizontales pour chaque fournisseur, plus bas = meilleur. Chaque label de
   l'axe x a un ⓘ avec la raison de la version.
4. **Méthodologie d'évaluation** : découpage, métrique, règle de décision en schéma.
5. **Données en entrée** : une carte par source, avec date de publication et champs en hover.
6. **Pipeline** : sources brutes → features reconstruites → modèle, en diagramme.
7. **Traitements détaillés** : un panneau par famille de features. Encadré « Conditions réelles
   d'utilisation » avec la règle de disponibilité. Pour les enrichissements, une légende fixe : donnée source
   (parallélogramme), filtre (cadre pointillé), calcul, feature produite.
8. **Modèle final** : features en puces, hyperparamètres.
9. **Notes et critiques** : encadré en bas de page.

Règles de contenu :
- Peu de texte, des schémas. Les détails vont en hover (`data-tip`), pas dans le corps.
- Chaque constante porte sa provenance : ⊞ vert si elle vient d'une grille (valeurs testées en hover),
  « a priori » sinon. Vérifier dans le code, pas de mémoire.
- Chaque chiffre vient d'un fichier de résultats. Le comparer au benchmark sur les mêmes lignes.

### Itération par commentaires

Après publication, l'utilisateur commente la page. Pour chaque commentaire (outil `ArtifactComments`) :

1. Lire le commentaire et vérifier dans le code et les README ce qu'il touche.
2. Appliquer la modification (`edits` sur le même `file_path`), puis répondre et résoudre le fil.
3. Un commentaire qui commence par `note:` ajoute une ligne dans « Notes et critiques » : reformuler
   proprement, sans rallonger.
4. Les réponses automatiques du fil peuvent contenir des erreurs ou annoncer des travaux lancés. Les vérifier
   et poster une correction si besoin. Ne jamais annoncer un calcul qui n'a pas été lancé.
