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

Prérequis : Git, Docker Desktop. Pour l'option B : Python 3.12 (ou [uv](https://docs.astral.sh/uv/)) et Node.js (compilation du CSS uniquement). Ollama est optionnel.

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
npm ci && npm run build:css   # Tailwind -> static/css/app.css (npm run watch:css pendant le dev)
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Dans l'image Docker, le CSS est compilé dans une étape Node séparée : l'image finale ne contient pas Node.

## Données de démonstration

```bash
python manage.py seed_demo            # charge le jeu de données fictif
python manage.py seed_demo --reset    # le recharge à l'identique
```

4 entreprises clientes, 18 tickets (dont 4 à classer par l'IA), commentaires, interventions et historique. Toutes les données sont **fictives** (domaines en `.example`). Mot de passe commun des comptes de démo : `demo-pass-2026`.

| Compte | Rôle | Voit |
|---|---|---|
| `admin` | Administrateur | Tout, y compris `/admin/` |
| `manager` | Responsable | Tous les tickets, statistiques |
| `karim`, `julie` | Techniciens | Tous les tickets, interventions |
| `paul`, `ines`, `marc`, `lea` | Clients | Uniquement les tickets de leur entreprise |

## Modèle de données

```mermaid
erDiagram
    Customer ||--o{ User : "emploie (rôle CLIENT)"
    Customer ||--o{ Ticket : "ouvre"
    User ||--o{ Ticket : "crée"
    User |o--o{ Ticket : "est assigné à"
    Category |o--o{ Ticket : "classe"
    Ticket }o--o{ Tag : "étiquettes (N-N)"
    Ticket ||--o{ Comment : "contient"
    Ticket ||--o{ TicketEvent : "historique"
    Ticket ||--o{ Intervention : "nécessite"
    User ||--o{ Intervention : "réalise"
    Ticket ||--o{ AISuggestion : "reçoit"
```

Règles garanties **par PostgreSQL** (contraintes `CHECK`), pas seulement par l'application :

- un utilisateur client est rattaché à une entreprise, un membre du personnel ne l'est pas ;
- un ticket résolu ou fermé a une date de résolution ;
- une intervention se termine après avoir commencé, et une intervention terminée a une date de fin.

Choix de suppression (`on_delete`) : une entreprise qui a des tickets ne peut pas être supprimée (`PROTECT`) ; supprimer un ticket supprime ses commentaires, interventions et historique (`CASCADE`) ; l'historique survit à la suppression de son auteur (`SET_NULL`).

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
