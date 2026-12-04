# WORKFLOW AI

Application web de gestion des demandes clients et des interventions techniques, assistée par une IA qui **propose** (catégorie, priorité, résumé) et un technicien qui **décide**.

> Projet en cours de construction. Ce README est complété à chaque étape.

## Stack

| Couche | Choix |
|---|---|
| Backend | Python 3.12, Django 5.2 LTS |
| Base de données | PostgreSQL 17 |
| Frontend | Templates Django, HTMX, Tailwind CSS |
| IA | Modèle local via Ollama (aucune donnée ne quitte la machine), fournisseur simulé pour les tests |
| Qualité | pytest-django, Ruff, GitHub Actions |
| Déploiement | Docker, Docker Compose, Gunicorn, WhiteNoise |

## Installation

Prérequis : Git, Docker Desktop, Python 3.12 (ou [uv](https://docs.astral.sh/uv/)). Ollama est optionnel.

### Option A : tout dans Docker

```bash
git clone <url-du-depot> workflow-ai
cd workflow-ai
cp .env.example .env          # puis renseigner SECRET_KEY
docker compose up --build
```

L'application répond sur http://localhost:8000.

### Option B : développement (PostgreSQL dans Docker, Django en local)

```bash
cp .env.example .env          # puis renseigner SECRET_KEY
docker compose up -d db       # PostgreSQL sur le port 5433
python -m venv .venv          # ou : uv venv --python 3.12 .venv
.venv\Scripts\activate        # Linux/macOS : source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
```

## Tests et qualité

```bash
pytest                        # tests (PostgreSQL doit tourner)
pytest --cov                  # avec couverture
ruff check . && ruff format --check .
```

La CI GitHub Actions exécute ces mêmes commandes sur un PostgreSQL 17, et vérifie qu'aucune migration n'a été oubliée.

## Configuration

Toute la configuration passe par des variables d'environnement (fichier `.env`, voir `.env.example`). Aucun secret n'est versionné.

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Clé de signature Django |
| `DEBUG` | Mode développement |
| `DATABASE_URL` | Connexion PostgreSQL |
| `AI_PROVIDER` | `fake`, `ollama` ou `none` |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Modèle local utilisé quand `AI_PROVIDER=ollama` |
