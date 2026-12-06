# WORKFLOW AI

[![CI](https://github.com/Alex-201Z/workflow-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Alex-201Z/workflow-ai/actions/workflows/ci.yml)

Application web de gestion des demandes clients et des interventions techniques, assistée par une IA qui **propose** (catégorie, priorité, résumé) et un technicien qui **décide**.

## Fonctionnalités

- **Portail client** : un client se connecte, ouvre une demande, suit son avancement, répond aux questions du support, confirme ou rouvre un ticket résolu. Il ne voit que les tickets de son entreprise.
- **Support** : liste filtrable (recherche, statut, priorité, catégorie, technicien, client), fiche ticket, prise en charge, workflow des statuts, commentaires publics et notes internes, interventions, historique complet.
- **Assistant IA** : proposition de catégorie et de priorité avec justification, résumé du ticket ; rien n'est appliqué sans validation humaine. Modèle local, mode sans IA.
- **Tableau de bord** : indicateurs, tickets par jour, par statut, par catégorie, charge des techniciens, taux d'acceptation des propositions de l'IA.
- **Rôles** : client, technicien, responsable, administrateur.

## Documentation

| Document | Contenu |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Applications, couches (avec leur équivalent Laravel), cycle d'une requête HTMX, modèle de données, workflow des statuts, tests, livraison |
| [docs/decisions.md](docs/decisions.md) | Les choix techniques : alternative écartée, raison, limite assumée |
| [docs/ia.md](docs/ia.md) | Conception de l'assistant IA, réponses aux exigences, mesures de performance |
| [docs/securite.md](docs/securite.md) | Matrice des droits, mesures de sécurité, confidentialité, ce qui n'est pas couvert |

## Développement assisté par IA

Ce projet a été développé avec un assistant de code IA (Claude Code), utilisé comme binôme et non comme générateur automatique :

- **Décisions** : le périmètre et les choix de produit (modèle local, portail client, interface en français, rôles) ont été arrêtés par l'auteur ; l'assistant propose, l'auteur tranche.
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

4 entreprises clientes, 18 tickets (dont 4 à classer par l'IA), commentaires, interventions et historique. Toutes les données sont **fictives** (domaines en `.example`). Mot de passe commun des comptes de démo : `demo-pass-2026`.

| Compte | Rôle | Voit |
|---|---|---|
| `admin` | Administrateur | Tout, y compris `/admin/` et la suppression de tickets |
| `manager` | Responsable | Tous les tickets, tableau de bord, gestion des clients |
| `karim`, `julie` | Techniciens | Tous les tickets, tableau de bord, assistant IA, interventions |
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

Détail des champs, workflow des statuts et couches de l'application : [docs/architecture.md](docs/architecture.md).

## Tableau de bord

Page d'accueil de l'équipe support (`/dashboard/`) ; un client arrive directement sur ses demandes.

- Indicateurs : tickets ouverts, critiques, sans technicien, à classer, créés / résolus sur 7 jours, temps moyen de résolution sur 30 jours.
- Graphiques : tickets créés par jour (30 jours), répartition par statut, tickets ouverts par catégorie, charge des techniciens, usage de l'assistant IA (taux de propositions acceptées, corrigées, rejetées).
- Chaque barre est un lien vers la liste des tickets filtrée correspondante.
- Graphiques en HTML et CSS, sans bibliothèque JavaScript ; chaque valeur est aussi écrite en chiffres, et un tableau de données accompagne l'histogramme.

Côté requêtes (`dashboard/queries.py`) :

- **Nombre de requêtes constant** : 7 requêtes SQL pour les données de la page (9 avec la session et l'utilisateur), quel que soit le volume ; un test le vérifie avec 2 puis 40 tickets.
- **Agrégats conditionnels** : `Count(..., filter=Q(...))` devient `COUNT(*) FILTER (WHERE ...)` en PostgreSQL, ce qui calcule les six indicateurs en une seule requête.
- **SQL brut, une fois, justifié** : pour compter les tickets par jour *y compris les jours sans ticket*, l'ORM ne sait pas générer le calendrier. La requête utilise `generate_series` (PostgreSQL) et une jointure externe. Les valeurs sont passées en paramètres, jamais concaténées dans la chaîne : pas d'injection SQL possible. Les dates sont calculées dans le fuseau `Europe/Paris`.

## Assistant IA

L'IA **propose**, un technicien **décide**. Elle n'écrit jamais dans un ticket : elle produit une `AISuggestion`, et seule une validation humaine l'applique.

| Fonction | Ce que l'IA renvoie | Effet sur le ticket |
|---|---|---|
| Classification | catégorie, priorité, justification, confiance (indicative) | aucun tant qu'un technicien n'a pas cliqué « Appliquer » (valeurs modifiables avant) |
| Résumé | résumé, problème, actions faites, actions restantes, informations manquantes | aucun : aide à la lecture |

```mermaid
flowchart LR
    T[Ticket] --> P[Prompt<br/>sans nom ni e-mail] --> F{Fournisseur}
    F -->|ollama| O[Modèle local]
    F -->|fake| K[Mots-clés, tests]
    O & K --> V[Validation Pydantic<br/>schéma + catégories réelles]
    V -->|valide| S[(AISuggestion<br/>PENDING)]
    V -->|invalide / panne| E[(AISuggestion<br/>FAILED)]
    S --> H{Technicien}
    H -->|Appliquer| A[Ticket mis à jour<br/>+ historique]
    H -->|Rejeter| R[Ticket inchangé]
```

Garde-fous :

- **Mode sans IA** : `AI_PROVIDER=none` masque l'assistant, tout le reste fonctionne.
- **Panne du modèle** : délai maximal (`AI_TIMEOUT_SECONDS`), erreurs converties en suggestion `FAILED` avec un bouton « Réessayer ». Le panneau IA est chargé après la page (HTMX), donc un modèle lent ne retarde jamais l'affichage du ticket.
- **Pas d'appel inutile** : une empreinte SHA-256 de l'entrée sert de cache ; le même ticket n'est pas renvoyé au modèle tant qu'il n'a pas changé. Proposition automatique uniquement pour un ticket non classé, une seule fois.
- **Quota** : `AI_DAILY_CALL_LIMIT` appels par jour.
- **Réponse non fiable par principe** : sortie structurée imposée au modèle (schéma JSON), puis revalidation côté serveur ; une catégorie inventée est refusée.
- **Confidentialité** : modèle local (aucune donnée ne sort de la machine) ; le prompt remplace les noms par « Client » / « Technicien » ; les journaux contiennent des métadonnées (modèle, latence, jetons, statut), jamais le texte du ticket.
- **Injection de prompt** : le texte du client est encadré par des balises `<ticket>` et présenté au modèle comme une donnée. Cela réduit le risque sans l'éliminer : c'est la validation humaine qui le neutralise.
- **Tests** : aucun test n'appelle un vrai modèle (fournisseur simulé, `httpx.MockTransport` pour le client Ollama).

### Utiliser le modèle local

```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M
# dans .env : AI_PROVIDER=ollama
python manage.py ai_warmup    # charge le modèle en mémoire avant une démo
```

Avec l'option A (Docker), Ollama reste installé sur la machine hôte : `docker-compose.yml` fait déjà pointer le conteneur vers `http://host.docker.internal:11434`. Mettre `AI_PROVIDER=ollama` dans `.env`, relancer `docker compose up -d`, puis `docker compose exec web python manage.py ai_warmup`.

Le premier chargement du modèle a pris de 26 s à 72 s selon les essais ; ensuite une classification répond en 3 à 4 s sur la machine de développement. Détails et mesures : [docs/ia.md](docs/ia.md).

## Tests et qualité

```bash
pytest                        # tests (PostgreSQL doit tourner)
pytest --cov                  # avec couverture
ruff check . && ruff format --check .
```

178 tests, couverture 92 %. La CI GitHub Actions exécute ces mêmes commandes sur un PostgreSQL 17, et vérifie qu'aucune migration n'a été oubliée.

## Configuration

Toute la configuration passe par des variables d'environnement (fichier `.env`, voir `.env.example`). Aucun secret n'est versionné.

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Clé de signature Django |
| `DEBUG` | Mode développement |
| `DATABASE_URL` | Connexion PostgreSQL |
| `AI_PROVIDER` | `fake`, `ollama` ou `none` |
| `AI_TIMEOUT_SECONDS`, `AI_DAILY_CALL_LIMIT` | Délai maximal d'un appel, nombre d'appels par jour |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Modèle local utilisé quand `AI_PROVIDER=ollama` |
