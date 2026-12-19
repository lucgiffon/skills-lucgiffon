---
name: sandbox-analysis
description: >
  Conduit une analyse data complète et reproductible dans un projet Python isolé avec uv.
  Initialise la structure du projet, acquiert les données (create_raw.py), réalise une EDA
  optionnelle (ydata-profiling), et implémente l'analyse dans main.py.
  Utiliser ce skill pour toute tâche d'analyse data, statistique ou data science sandbox,
  y compris celles qui nécessitent une EDA préalable ou qui appellent des lambdas du dépôt.
---

## Variables

**Requises — demander à l'utilisateur si manquantes avant toute action :**
- `BRANCH_NAME` — nom du répertoire sandbox et de la branche git (ex: `kd-123-mon-analyse`)
- `TASK_DESCRIPTION` — description détaillée de l'analyse à réaliser

**Déduites du dépôt (demander si la doc ne les donne pas) :**
- `PROJECT_ROOT` — chemin absolu du dépôt (`git rev-parse --show-toplevel`). Les sandboxes vivent dans `{PROJECT_ROOT}/sandbox/`.
- `SANDBOX_S3_URI` — préfixe S3 où sauvegarder les `_local/` (ex: `s3://mon-bucket-sandbox`). Si le projet n'en a pas, sauter les étapes de synchronisation S3.
- `AWS_CREDENTIALS_FILE`, `AWS_PROFILE_NAME` — fichier de credentials et profil AWS imposés par le projet, s'il y en a.

**Optionnelles :**
- `DATA_SOURCE_DESCRIPTION` — description de la source de données (chemin, table SQL, bucket S3, URL API, etc.) → active le **Sous-skill A**
- `LAMBDA_PACKAGES` — liste des répertoires lambda à utiliser (ex: `mon-lambda-inference`) → active le **Sous-skill C**. `LAMBDAS_DIR` est le dossier des lambdas dans le dépôt (ex: `packages/lambdas`), à lire dans la doc.

**PostgreSQL (si source PostgreSQL) — obligatoires, ne jamais inférer :**
- `PG_HOST`, `PG_PORT`, `PG_USER`, `PG_PASSWORD`

**Règle critique — variables d'environnement :**
Ne jamais lire ni afficher les valeurs d'un fichier `.env` (via `Read`, `cat`, ou tout autre moyen). Charger les variables dans l'environnement shell avec `source` et les référencer uniquement via `$VAR_NAME` dans les commandes.

**Règle critique — credentials AWS :**
Si le projet impose un fichier de credentials ou un profil AWS, tout script ou cellule qui accède à AWS (S3, lambda, Glue, boto3) doit définir ces deux variables **en tête, avant tout client boto3 ou appel `aws`** :
```python
os.environ["AWS_SHARED_CREDENTIALS_FILE"] = "{AWS_CREDENTIALS_FILE}"
os.environ["AWS_DEFAULT_PROFILE"] = "{AWS_PROFILE_NAME}"
```

**Règle critique — `.env` LOCAL uniquement :**
Le fichier `.env` à utiliser est **toujours et exclusivement** `sandbox/{BRANCH_NAME}/.env`. Ne jamais sourcer un `.env` depuis un autre répertoire du projet (ex: le `.env` à la racine du dépôt). Si le `.env` local est absent, stopper et demander à l'utilisateur de le créer à partir de `.env.sample`.

**À déduire de `TASK_DESCRIPTION` :**
- `LIBRARIES` — librairies Python nécessaires (pandas, matplotlib, scikit-learn, etc.)
- `LIBRARIES_LOCALES` — librairies locales Python nécessaires
- `SOURCE_TYPE` — `local_file`, `s3`, `postgres`, `api`, ou `other`

---

## Workflow

```
1. Vérifier les variables
2. Initialiser le projet (uv, structure, .gitignore, README)
3. [si DATA_SOURCE_DESCRIPTION]   → Sous-skill A : create_raw.py
   3a. [si postgres et schéma inconnu] → Découverte du schéma (A.1bis)
4. [si EDA demandée ou utile]     → Sous-skill B : make_eda.py + slim_eda_json.py
5. [si DATA_ACCESS_INSTRUCTION    → data_exploration.py (exécutable par Claude)
    sans Sous-skill A ni B]
6. [si LAMBDA_PACKAGES]           → Sous-skill C : intégration d'une lambda du dépôt
7. Implémenter main.py (ne pas exécuter)
8. [si SANDBOX_S3_URI]            → Rappeler la synchronisation S3
```

---

## 1. Vérification des variables

Si `BRANCH_NAME` ou `TASK_DESCRIPTION` sont absents, les demander avant de continuer.

Pour PostgreSQL : si `PG_HOST`, `PG_PORT`, `PG_USER`, ou `PG_PASSWORD` sont absents, les demander explicitement — ne jamais les deviner ni utiliser de valeurs par défaut.

Si la source est PostgreSQL et que le fichier `.env` dans le répertoire sandbox n'est pas présent ou n'a pas été spécifié par l'utilisateur, demander à l'utilisateur de le créer en se basant sur `.env.sample` avant de continuer.

---

## 2. Initialisation du projet

```bash
uv init sandbox/{BRANCH_NAME}
```

Depuis `sandbox/{BRANCH_NAME}` :

```bash
uv add {LIBRARIES}
```

Si dépendances locales : `uv add --editable {LIBRARIES_LOCALES}`

Créer `sandbox/{BRANCH_NAME}/.python-version` contenant `3.11`.

Créer le répertoire `_local/` :

```bash
mkdir -p sandbox/{BRANCH_NAME}/_local
```

> **Règle :** les fichiers de données du répertoire `sandbox/` ne sont **jamais committés**. Toutes les données (brutes, intermédiaires, résultats) vont dans `_local/`. Synchroniser vers `{SANDBOX_S3_URI}/{BRANCH_NAME}/`.

---

## 3. README.md

Créer `sandbox/{BRANCH_NAME}/README.md` avec :
- Nom de la tâche (`BRANCH_NAME`)
- Résumé de l'objectif (`TASK_DESCRIPTION`)
- Points d'entrée des scripts

---

## Sous-skill A — Acquisition des données

**Déclencher quand :** `DATA_SOURCE_DESCRIPTION` est fourni.

### A.1 Évaluation du volume

### A.1bis — Découverte du schéma PostgreSQL

**Déclencher quand :** `SOURCE_TYPE = postgres` ET le schéma des tables à requêter n'est pas connu.

1. Vérifier que le fichier `sandbox/{BRANCH_NAME}/.env` existe.
   - Si absent : **stopper et demander à l'utilisateur de le créer** en se basant sur `sandbox/{BRANCH_NAME}/.env.sample`.
   - Ne jamais lire ni afficher les valeurs du `.env` — charger les variables dans l'environnement shell via `source`.
2. Lister les tables disponibles :

```bash
source sandbox/{BRANCH_NAME}/.env && PGPASSWORD="$PG_PASSWORD" psql -h "$PG_HOST" -p "$PG_PORT" -U "$PG_USER" -d "$PG_DB" \
  -c "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"
```

3. Pour chaque table pertinente, découvrir le schéma :

```bash
source sandbox/{BRANCH_NAME}/.env && PGPASSWORD="$PG_PASSWORD" psql -h "$PG_HOST" -p "$PG_PORT" -U "$PG_USER" -d "$PG_DB" \
  -c "SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_name = '<table>' ORDER BY ordinal_position;"
```

4. Utiliser les résultats pour construire la requête SQL dans `create_raw.py`.

> Ne jamais interpoler manuellement les valeurs `$PG_*` — toujours les référencer via leur nom de variable après `source .env`.

---

Avant d'écrire le script, évaluer si la requête pourrait dépasser 1 Go ou extraire une table entière :
- Volume estimé > 1 Go ou extraction sans filtre (`SELECT *` sans `WHERE`, bucket entier, etc.) → **demander confirmation**.
- Requête ciblée (filtre temporel, sous-ensemble de colonnes, échantillon) → continuer directement.

### A.2 Création de create_raw.py

Créer `sandbox/{BRANCH_NAME}/create_raw.py`.

Ce fichier doit :
- Télécharger / extraire les données depuis `DATA_SOURCE_DESCRIPTION`
- Stocker le résultat brut dans `_local/raw/`
- Ne jamais écraser des données existantes sans vérification (`if not Path(...).exists()`)
- Être divisé en cellules `# %%` pour une exécution cellule par cellule
- Respecter les règles de style du projet (Python 3.11, snake_case, type hints, imports ordonnés, logging avec `%` formatting)

> **Règle critique — chemins absolus :**
> Ne jamais utiliser `__file__` dans les scripts sandbox. Les scripts sont exécutés cellule par cellule dans une console Python (VS Code interactive, Jupyter, etc.) où `__file__` n'est pas défini.
> Toujours définir `BASE_DIR` comme chemin absolu hardcodé (remplacer `{PROJECT_ROOT}` par sa valeur réelle) :
> ```python
> BASE_DIR = Path("{PROJECT_ROOT}/sandbox/{BRANCH_NAME}")
> ```

**Templates par type de source :**

**`local_file`** :
```python
# %%
import shutil
from pathlib import Path

BASE_DIR = Path("{PROJECT_ROOT}/sandbox/{BRANCH_NAME}")
SRC = Path("<chemin source indiqué par l'utilisateur>")
DST = BASE_DIR / "_local" / "raw" / SRC.name
DST.parent.mkdir(parents=True, exist_ok=True)
if not DST.exists():
    shutil.copy2(SRC, DST)
    print(f"✓ Copié : {DST}")
```

**`s3`** :
```python
# %%
import os
import subprocess
from pathlib import Path

os.environ["AWS_SHARED_CREDENTIALS_FILE"] = "{AWS_CREDENTIALS_FILE}"
os.environ["AWS_DEFAULT_PROFILE"] = "{AWS_PROFILE_NAME}"

BASE_DIR = Path("{PROJECT_ROOT}/sandbox/{BRANCH_NAME}")
DST = BASE_DIR / "_local" / "raw"
DST.mkdir(parents=True, exist_ok=True)
S3_URI = "<s3://bucket/prefix>"
subprocess.run(["aws", "s3", "sync", S3_URI, str(DST)], check=True)
```

**`postgres`** :
```python
# %%
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

BASE_DIR = Path("{PROJECT_ROOT}/sandbox/{BRANCH_NAME}")
load_dotenv(BASE_DIR / ".env")

engine = create_engine(
    f"postgresql+psycopg2://{os.environ['PG_USER']}:{os.environ['PG_PASSWORD']}"
    f"@{os.environ['PG_HOST']}:{os.environ['PG_PORT']}/{os.environ['PG_DB']}"
)

# %%
QUERY = """
<requête SQL décrite par l'utilisateur>
"""

DST = BASE_DIR / "_local" / "raw" / "data.parquet"
DST.parent.mkdir(parents=True, exist_ok=True)
if not DST.exists():
    df = pd.read_sql(QUERY, engine)
    df.to_parquet(DST, index=False)
    print(f"✓ {len(df)} lignes → {DST}")
```

Pour PostgreSQL, ajouter `python-dotenv`, `sqlalchemy`, `psycopg2-binary`, `pandas` aux dépendances uv si absentes.

Créer `sandbox/{BRANCH_NAME}/.env.sample` (jamais `.env`) et le **committer** — il sert de référence pour savoir quelles variables configurer :
```
PG_HOST=
PG_PORT=
PG_USER=
PG_PASSWORD=
PG_DB=
```

**`api`** :
```python
# %%
import json
from pathlib import Path

import httpx

BASE_DIR = Path("{PROJECT_ROOT}/sandbox/{BRANCH_NAME}")
URL = "<URL indiquée par l'utilisateur>"
PARAMS = {}  # à compléter selon la description

DST = BASE_DIR / "_local" / "raw" / "response.json"
DST.parent.mkdir(parents=True, exist_ok=True)
if not DST.exists():
    r = httpx.get(URL, params=PARAMS)
    r.raise_for_status()
    DST.write_text(json.dumps(r.json(), ensure_ascii=False, indent=2))
    print(f"✓ → {DST}")
```

### A.3 README — Source des données

Ajouter dans `README.md` :

```markdown
## Source des données

<Description de la source : type, emplacement, requête ou chemin utilisé>

Le script `create_raw.py` télécharge les données brutes dans `_local/raw/`.
Ne jamais committer ce répertoire — synchroniser vers S3 à la place :

```bash
aws s3 sync sandbox/{BRANCH_NAME}/_local/ {SANDBOX_S3_URI}/{BRANCH_NAME}/
```

### Variables d'environnement (PostgreSQL)

Copier `.env.sample` en `.env` et remplir les valeurs :

```bash
cp .env.sample .env
# éditer .env avec les vraies valeurs de connexion
```

Le fichier `.env` n'est jamais commité. `.env.sample` liste les variables requises.
```

### A.4 Instructions à l'utilisateur

Ne pas exécuter `create_raw.py`. Indiquer à l'utilisateur :

```bash
cd sandbox/{BRANCH_NAME}
uv run python create_raw.py
```

Pour PostgreSQL : rappeler que les variables d'environnement doivent être définies dans un fichier `.env` à la racine de `sandbox/{BRANCH_NAME}/` (non commité). Le fichier `.env.sample` commité liste les variables requises — copier et remplir :

```bash
cp sandbox/{BRANCH_NAME}/.env.sample sandbox/{BRANCH_NAME}/.env
# puis éditer .env avec les vraies valeurs
```

---

## Sous-skill B — EDA avec ydata-profiling

**Déclencher quand :** une EDA est demandée explicitement ou est utile pour informer l'analyse.

### B.1 Ajout de ydata-profiling

```bash
uv add ydata-profiling
```

### B.2 Création de scripts/slim_eda_json.py

Créer `sandbox/{BRANCH_NAME}/scripts/slim_eda_json.py` :

```python
"""Réduit le JSON ydata-profiling à l'essentiel pour la lecture par Claude."""
import json
import sys
from pathlib import Path


def slim_profile(raw: dict) -> dict:
    table = raw.get("table", {})
    n_rows = table.get("n", 0)
    alerts = [
        {"column": a.get("column_name"), "type": a.get("alert_type")}
        for a in raw.get("alerts", [])
    ]
    variables: dict = {}
    for col, stats in raw.get("variables", {}).items():
        col_type = stats.get("type")
        entry: dict = {"type": col_type, "missing_pct": stats.get("p_missing", 0)}
        if col_type == "Numeric":
            for k in ("mean", "std", "min", "max", "skewness", "kurtosis", "p25", "p50", "p75"):
                if k in stats:
                    entry[k] = stats[k]
        elif col_type in ("Categorical", "Boolean"):
            n_distinct = stats.get("n_distinct") or 0
            all_values = stats.get("value_counts_without_nan", {})
            entry["n_distinct"] = n_distinct
            if n_rows and n_distinct < 0.3 * n_rows:
                entry["top_values"] = dict(all_values.items())
            else:
                entry["top_values"] = dict(list(all_values.items())[:10])
        variables[col] = entry
    strong_corrs: list = []
    for corr_block in raw.get("correlations", {}).values():
        cols = list(corr_block.get("columns", {}).keys())
        for i, col_a in enumerate(cols):
            for col_b in cols[i + 1:]:
                r = corr_block["columns"].get(col_a, {}).get(col_b)
                if r is not None and abs(r) > 0.3:
                    strong_corrs.append({"col_a": col_a, "col_b": col_b, "r": round(r, 3)})
    return {
        "overview": {
            "n_rows": table.get("n"),
            "n_cols": table.get("n_var"),
            "missing_cells_pct": table.get("p_cells_missing"),
            "duplicate_rows_pct": table.get("p_duplicates"),
            "memory_mb": round(table.get("memory_size", 0) / 1e6, 2),
        },
        "alerts": alerts,
        "variables": variables,
        "strong_correlations": strong_corrs,
    }


if __name__ == "__main__":
    raw_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    raw = json.loads(raw_path.read_text())
    slim = slim_profile(raw)
    out_path.write_text(json.dumps(slim, ensure_ascii=False, indent=2))
    ratio = (1 - out_path.stat().st_size / raw_path.stat().st_size) * 100
    print(f"✓ {raw_path.name} → {out_path.name} ({ratio:.0f}% réduit)")
```

### B.3 Création de make_eda.py

Créer `sandbox/{BRANCH_NAME}/make_eda.py` en adaptant `{{FILENAME}}` et la fonction de lecture au fichier réel :

```python
# %%
import subprocess
from pathlib import Path

import pandas as pd
from ydata_profiling import ProfileReport

# %%
DATA_FILE = Path("_local/raw/{{FILENAME}}")
OUT_DIR = Path("_local/eda")
OUT_DIR.mkdir(parents=True, exist_ok=True)

df = pd.read_parquet(DATA_FILE)  # adapter : read_csv, read_json, etc.
print(f"✓ {len(df)} lignes, {len(df.columns)} colonnes")

# %%
profile = ProfileReport(df, title="EDA", minimal=True)
profile.to_file(OUT_DIR / "eda.html")
profile.to_file(OUT_DIR / "eda_raw.json")
print("✓ eda.html + eda_raw.json générés")

# %%
result = subprocess.run(
    ["uv", "run", "python", "scripts/slim_eda_json.py",
     str(OUT_DIR / "eda_raw.json"), str(OUT_DIR / "eda_slim.json")],
    capture_output=True, text=True, check=True,
)
print(result.stdout)
```

Instructions à l'utilisateur :

```bash
cd sandbox/{BRANCH_NAME}
uv run python make_eda.py
```

### B.4 Lecture de eda_slim.json

Après exécution par l'utilisateur, lire `sandbox/{BRANCH_NAME}/_local/eda/eda_slim.json` et synthétiser :
- Dimensions et types de colonnes
- Colonnes avec missing values > 5%
- Alertes ydata-profiling notables (constantes, très skewed, haute cardinalité)
- Corrélations fortes (|r| > 0.3) pertinentes pour le besoin
- Décisions de préprocessing : imputation, transformations, sélection de variables

Écrire un court résumé analytique (5–10 lignes) avant de coder `main.py`.

**Gestion des erreurs EDA :**
- *ydata-profiling lent sur gros dataset* → `minimal=True` est déjà activé. Si encore lent : ajouter `df = df.sample(min(50_000, len(df)))` avant le profiling.
- *JSON trop volumineux malgré le slim* → vérifier que `slim_eda_json.py` s'est bien exécuté. En fallback : utiliser `df.describe(include='all').to_json()`.

---

## Sous-skill C — Lambda du dépôt

**Déclencher quand :** `LAMBDA_PACKAGES` est fourni et l'analyse appelle le handler d'une lambda du dépôt.

Tout package lambda dont le handler suit la signature AWS `lambda_handler(event, context)` convient.

### C.1 Lecture du contrat d'entrée

**Avant tout code**, pour chaque lambda dans `LAMBDA_PACKAGES` :

1. Repérer le fichier handler à la racine du package : `lambda_*.py` (ex: `lambda_mon_package.py`).
2. Repérer le fichier de validation dans `src/<package>/` : `validation.py` ou `validation_models.py`.
3. Lire ce fichier **entièrement** — le modèle Pydantic qu'il contient est la seule source de vérité pour les champs acceptés, leurs types, valeurs par défaut et contraintes.

### C.2 Installation du package lambda

```bash
uv add --editable {PROJECT_ROOT}/{LAMBDAS_DIR}/{LAMBDA_PACKAGE_DIR}
```

Les dépendances locales transitives du lambda sont résolues automatiquement via `[tool.uv.sources]` — aucune commande supplémentaire.

### C.3 Bloc sys.path dans main.py

En tête de `main.py`, avant tout autre import :

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path("{PROJECT_ROOT}") / "{LAMBDAS_DIR}" / "{LAMBDA_PACKAGE_DIR}"))
```

### C.4 Import et appel du handler

```python
from {HANDLER_MODULE} import lambda_handler  # ex: lambda_mon_package

result = lambda_handler(event_dict, None)
assert result["statusCode"] == 200, result["body"]

import json
body = json.loads(result["body"])
```

La signature est toujours `lambda_handler(event: dict, context) -> dict`.
La réponse est toujours `{"statusCode": 200|500, "body": "<json string>"}`.

### Variables d'environnement des lambdas

Lire la doc du package et le handler pour connaître les variables attendues : nom de l'environnement (souvent une valeur `local` qui coupe le monitoring et les vrais secrets), secrets, modèles. En local, garder les valeurs qui n'appellent pas la production.

Si le projet impose des credentials AWS, définir les deux variables en tête de `main.py`, avant l'import du handler :

```python
import os

os.environ["AWS_SHARED_CREDENTIALS_FILE"] = "{AWS_CREDENTIALS_FILE}"
os.environ["AWS_DEFAULT_PROFILE"] = "{AWS_PROFILE_NAME}"
```

Vérifier les `os.environ.get(...)` dans le module handler pour les variables supplémentaires.

---

## 4. Implémentation dans main.py

Modifier `sandbox/{BRANCH_NAME}/main.py` pour réaliser `TASK_DESCRIPTION`.

Règles de style :
- Python 3.11, ligne max 120 caractères
- `snake_case` pour fonctions et variables
- Type hints sur toutes les signatures de fonctions
- Imports ordonnés : stdlib → third-party → local
- Pas de docstrings, commentaires uniquement pour le code non évident
- Logging avec `%` formatting, jamais de f-strings dans les logs
- Script divisé en cellules `# %%` pour une exécution cellule par cellule
- Fichiers intermédiaires, données brutes et résultats dans `_local/` (jamais committés)

**Ne pas exécuter `main.py`.** Indiquer à l'utilisateur :

```bash
cd sandbox/{BRANCH_NAME}
uv run python main.py
```

---

## 6. Synchronisation S3 (si `SANDBOX_S3_URI`)

Rappeler à l'utilisateur de sauvegarder les données du répertoire `_local/` vers S3 :

```bash
aws s3 sync sandbox/{BRANCH_NAME}/_local/ {SANDBOX_S3_URI}/{BRANCH_NAME}/
```

Ajouter une section **Données** dans `README.md` :

```markdown
## Données

Les données sont stockées dans `_local/` (non commité). Pour les récupérer depuis S3 :

```bash
aws s3 sync {SANDBOX_S3_URI}/{BRANCH_NAME}/ sandbox/{BRANCH_NAME}/_local/
```
```

---

## Référence — structure de eda_slim.json

```json
{
  "overview": {
    "n_rows": 1000,
    "n_cols": 12,
    "missing_cells_pct": 0.03,
    "duplicate_rows_pct": 0.0,
    "memory_mb": 0.4
  },
  "alerts": [
    {"column": "age", "type": "SKEWED"},
    {"column": "id", "type": "UNIQUE"}
  ],
  "variables": {
    "price": {
      "type": "Numeric",
      "missing_pct": 0.01,
      "mean": 245.3,
      "std": 88.1,
      "min": 10.0,
      "max": 999.0,
      "skewness": 1.4
    },
    "category": {
      "type": "Categorical",
      "missing_pct": 0.0,
      "n_distinct": 5,
      "top_values": {"A": 320, "B": 280}
    }
  },
  "strong_correlations": [
    {"col_a": "price", "col_b": "surface", "r": 0.78}
  ]
}
```