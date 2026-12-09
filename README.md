# WORKFLOW AI

[![CI](https://github.com/Alex-201Z/workflow-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Alex-201Z/workflow-ai/actions/workflows/ci.yml)

Application web de gestion des demandes clients et des interventions techniques : les clients ouvrent et suivent leurs demandes, l'équipe support les classe, les traite et en garde l'historique.

## Fonctionnalités

- **Portail client** : un client se connecte, ouvre une demande, suit son avancement, répond aux questions du support, confirme ou rouvre un ticket résolu. Il ne voit que les tickets de son entreprise.
- **Support** : liste filtrable (recherche, statut, priorité, catégorie, technicien, client), fiche ticket, prise en charge, workflow des statuts, commentaires publics et notes internes, interventions, historique complet.
- **Tableau de bord** : indicateurs, tickets par jour, par statut, par catégorie, charge des techniciens.
- **Rôles** : client, technicien, responsable, administrateur.

## Pistes d'évolution

- **Assistant IA** : proposer une catégorie, une priorité et un résumé à partir du texte du ticket, avec un modèle exécuté en local (aucune donnée client ne sort), et toujours une validation par un technicien avant d'appliquer quoi que ce soit.
- Écrans de gestion des comptes utilisateurs, des catégories et des étiquettes (aujourd'hui créés par `seed_demo`).
- Traitements en arrière-plan (Celery), mesure d'audience (Umami), traduction anglaise de l'interface.

## Documentation

| Document | Contenu |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Applications, couches (avec leur équivalent Laravel), cycle d'une requête HTMX, modèle de données, workflow des statuts, tests, livraison |
| [docs/decisions.md](docs/decisions.md) | Les choix techniques : alternative écartée, raison, limite assumée |
| [docs/securite.md](docs/securite.md) | Matrice des droits, mesures de sécurité, confidentialité, ce qui n'est pas couvert |

## Développement assisté par IA

Ce projet a été développé avec un assistant de code IA (Claude Code), utilisé comme binôme et non comme générateur automatique :

- **Décisions** : le périmètre et les choix de produit (portail client, interface en français, rôles, fonctionnalités retenues ou retirées) ont été arrêtés par l'auteur ; l'assistant propose, l'auteur tranche.
- **Méthode** : un plan avant chaque fonctionnalité, puis le code, les tests, et une vérification dans le navigateur avant de passer à la suite.
- **Contrôle** : aucune fonctionnalité n'est considérée comme terminée sans tests ; la CI rejoue Ruff, la vérification des migrations et toute la suite de tests à chaque envoi.
- **Explicabilité** : chaque choix est documenté avec l'alternative écartée et sa limite ([docs/decisions.md](docs/decisions.md)), pour pouvoir être expliqué et défendu.
- **Traçabilité** : les commits écrits avec l'assistant portent la mention `Co-Authored-By`.

## Stack

| Couche | Choix |
|---|---|
| Backend | Python 3.12, Django 5.2 LTS |
| Base de données | PostgreSQL 17 |
| Frontend | Templates Django, HTMX, Tailwind CSS |
| Qualité | pytest-django, Ruff, GitHub Actions |
| Déploiement | Docker, Docker Compose, Gunicorn, WhiteNoise |

## Installation

Prérequis : Git, Docker Desktop. Pour l'option B : Python 3.12 (ou [uv](https://docs.astral.sh/uv/)) et Node.js (compilation du CSS uniquement).

### Option A : tout dans Docker

```bash
git clone <url-du-depot> workflow-ai
cd workflow-ai
cp .env.example .env          # puis renseigner SECRET_KEY
docker compose up --build
docker compose exec web python manage.py seed_demo   # dans un second terminal
```

L'application répond sur http://localhost:8000 (les migrations sont appliquées au démarrage du conteneur).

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

### Mode démo (sans DEBUG, en local)

Pour présenter l'application comme en production (pages 404/500 de l'application, aucune page technique de Django, pas de barre de débogage) sans passer par Docker :

```powershell
$env:DEBUG="False"                          # d'abord : collectstatic doit produire le manifeste WhiteNoise
python manage.py collectstatic --noinput    # WhiteNoise sert ensuite staticfiles/
python manage.py runserver 127.0.0.1:8010
```

Relancer `collectstatic` (toujours avec `DEBUG=False`) après toute modification du CSS. Sans manifeste, chaque page répond « Missing staticfiles manifest entry ».

## Données de démonstration

```bash
python manage.py seed_demo            # charge le jeu de données fictif
python manage.py seed_demo --reset    # le recharge à l'identique
```

4 entreprises clientes, 18 tickets (dont 4 encore à classer), commentaires, interventions et historique. Toutes les données sont **fictives** (domaines en `.example`). Mot de passe commun des comptes de démo : `demo-pass-2026`.

| Compte | Rôle | Voit |
|---|---|---|
| `admin` | Administrateur | Tout, y compris la suppression de tickets |
| `manager` | Responsable | Tous les tickets, tableau de bord, gestion des clients |
| `karim`, `julie` | Techniciens | Tous les tickets, tableau de bord, prise en charge, interventions |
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
```

Règles garanties **par PostgreSQL** (contraintes `CHECK`), pas seulement par l'application :

- un utilisateur client est rattaché à une entreprise, un membre du personnel ne l'est pas ;
- un ticket résolu ou fermé a une date de résolution ;
- une intervention se termine après avoir commencé, et une intervention terminée a une date de fin.

Choix de suppression (`on_delete`) : une entreprise qui a des tickets ne peut pas être supprimée (`PROTECT`) ; supprimer un ticket supprime ses commentaires, interventions et historique (`CASCADE`) ; l'historique survit à la suppression de son auteur (`SET_NULL`).

Détail des champs, workflow des statuts et couches de l'application : [docs/architecture.md](docs/architecture.md).

## Tableau de bord

Page d'accueil de l'équipe support (`/dashboard/`) ; un client arrive directement sur ses demandes.

- Indicateurs : tickets ouverts, critiques, sans technicien, à classer, créés / résolus sur 7 jours, temps moyen de résolution sur 30 jours.
- Graphiques : tickets créés par jour (30 jours), répartition par statut, tickets ouverts par catégorie, charge des techniciens, activité récente.
- Chaque barre est un lien vers la liste des tickets filtrée correspondante.
- Graphiques en HTML et CSS, sans bibliothèque JavaScript ; chaque valeur est aussi écrite en chiffres, et un tableau de données accompagne l'histogramme.

Côté requêtes (`dashboard/queries.py`) :

- **Nombre de requêtes constant** : 6 requêtes SQL pour les données de la page (8 avec la session et l'utilisateur), quel que soit le volume ; un test le vérifie avec 2 puis 40 tickets.
- **Agrégats conditionnels** : `Count(..., filter=Q(...))` devient `COUNT(*) FILTER (WHERE ...)` en PostgreSQL, ce qui calcule les six indicateurs en une seule requête.
- **SQL brut, une fois, justifié** : pour compter les tickets par jour *y compris les jours sans ticket*, l'ORM ne sait pas générer le calendrier. La requête utilise `generate_series` (PostgreSQL) et une jointure externe. Les valeurs sont passées en paramètres, jamais concaténées dans la chaîne : pas d'injection SQL possible. Les dates sont calculées dans le fuseau `Europe/Paris`.

## Tests et qualité

```bash
pytest                        # tests (PostgreSQL doit tourner)
pytest --cov                  # avec couverture
ruff check . && ruff format --check .
```

129 tests, couverture 93 %. La CI GitHub Actions exécute ces mêmes commandes sur un PostgreSQL 17, et vérifie qu'aucune migration n'a été oubliée.

## Configuration

Toute la configuration passe par des variables d'environnement (fichier `.env`, voir `.env.example`). Aucun secret n'est versionné.

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Clé de signature Django |
| `DEBUG` | Mode développement |
| `DATABASE_URL` | Connexion PostgreSQL |
