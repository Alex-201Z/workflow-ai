# Architecture

## Vue d'ensemble

Une application Django « monolithe modulaire » : un seul déploiement, découpé en applications qui ont chacune une responsabilité. Le serveur rend le HTML ; HTMX remplace des fragments de page sans écrire de JavaScript applicatif.

```mermaid
flowchart LR
    B[Navigateur<br/>HTML + HTMX] -- requêtes HTTP --> D
    subgraph D[Django]
        direction TB
        A[accounts<br/>utilisateurs, rôles, permissions]
        C[customers<br/>entreprises clientes]
        T[tickets<br/>tickets, commentaires,<br/>historique, interventions]
        I[ai<br/>suggestions IA]
        DB2[dashboard<br/>indicateurs]
    end
    D -- ORM / SQL --> P[(PostgreSQL 17)]
    I -- HTTP JSON --> O[Ollama<br/>modèle local]
```

| Application | Responsabilité | Fichiers clés |
|---|---|---|
| `config` | Réglages (lus depuis l'environnement), routes racine | `settings.py`, `urls.py` |
| `accounts` | Utilisateur personnalisé avec rôle, **toutes** les règles de permission | `models.py`, `permissions.py` |
| `customers` | Entreprises clientes | `models.py`, `views.py` |
| `tickets` | Cœur métier : tickets, workflow des statuts, commentaires, interventions, historique | `models.py`, `services.py`, `views.py` |
| `ai` | Fournisseurs IA, prompts, validation, suggestions et validation humaine | `providers/`, `services.py`, `schemas.py` |
| `dashboard` | Indicateurs et graphiques (lecture seule) | `queries.py`, `views.py` |
| `common` | Petits outils partagés (style des formulaires, conservation des filtres) | `forms.py`, `views.py` |

## Les couches, et leur équivalent Laravel

Une requête traverse toujours les mêmes étages. Chaque étage a un rôle unique.

```mermaid
flowchart LR
    U[urls.py] --> V[Vue] --> F[Formulaire] --> S[Service] --> M[Modèle / ORM] --> P[(PostgreSQL)]
    V --> G[Gabarit HTML]
```

| Étage Django | Rôle ici | Équivalent Laravel |
|---|---|---|
| `urls.py` | Associe une URL à une vue | `routes/web.php` |
| Vue (`views.py`) | Mince : vérifie l'accès, lit le formulaire, appelle un service, choisit la réponse | Contrôleur |
| Formulaire (`forms.py`) | Valide et nettoie les données reçues ; liste blanche des champs | FormRequest |
| Service (`services.py`) | Règles métier, dans une transaction ; écrit l'historique | Classe de service / Action |
| Modèle (`models.py`) | Structure des données, contraintes, requêtes réutilisables (`visible_to`) | Modèle Eloquent + scopes |
| `accounts/permissions.py` | Qui a le droit de faire quoi | Policies / Gates |
| `LoginRequiredMiddleware` | Toute page exige une connexion, sauf exception explicite | Middleware `auth` sur toutes les routes |
| Gabarit (`templates/`) | HTML rendu côté serveur | Blade |
| Commande (`management/commands/`) | `seed_demo`, `ai_warmup` | Commande Artisan |
| Factories (`tests/factories.py`) | Données de test | Model factories |

Pourquoi une couche service : un même changement (par exemple « passer un ticket en cours ») est déclenché depuis plusieurs endroits (bouton de statut, « Prendre en charge », réponse d'un client). La règle et l'écriture de l'historique vivent à un seul endroit, testé directement sans passer par HTTP.

## Cycle d'une requête HTMX : ajouter un commentaire

```mermaid
sequenceDiagram
    participant N as Navigateur
    participant V as tickets.views.add_comment
    participant S as tickets.services.add_comment
    participant P as PostgreSQL
    N->>V: POST /tickets/7/comments/ (en-têtes HX-Request, X-CSRFToken)
    V->>V: ticket visible par l'utilisateur ? (sinon 404)
    V->>V: CommentForm valide ?
    V->>S: add_comment(ticket, author, body)
    S->>P: BEGIN, puis SELECT ... FOR UPDATE (verrou du ticket)
    S->>P: INSERT commentaire + ligne d'historique
    S->>P: client qui répond à un ticket « en attente » : statut -> « en cours »
    S->>P: COMMIT
    V-->>N: fragment HTML : liste des commentaires<br/>+ badge de statut et historique (hx-swap-oob)
```

Sans HTMX (JavaScript désactivé), le même formulaire fait un POST classique suivi d'une redirection (motif Post/Redirect/Get) : la page fonctionne aussi, simplement avec un rechargement.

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

    User {
        string role "ADMIN, MANAGER, TECHNICIAN, CLIENT"
    }
    Ticket {
        string status "NEW, PENDING, IN_PROGRESS, RESOLVED, CLOSED"
        int priority "1 basse à 4 critique"
        datetime resolved_at
    }
    TicketEvent {
        string event_type
        string old_value
        string new_value
    }
    AISuggestion {
        string kind "CLASSIFICATION, SUMMARY"
        string status "PENDING, ACCEPTED, MODIFIED, REJECTED, FAILED"
        jsonb payload
        string input_hash "SHA-256 de l'entrée"
    }
```

Règles garanties par PostgreSQL (contraintes `CHECK`), donc vraies même si on écrit en base sans passer par l'application :

- un utilisateur client est rattaché à une entreprise, un membre du personnel ne l'est pas ;
- un ticket résolu ou fermé a une date de résolution ;
- une intervention se termine après avoir commencé ; une intervention terminée a une date de fin.

Les règles qui dépendent d'une autre table (« seul un technicien peut être assigné ») sont dans les formulaires et les services : une contrainte `CHECK` ne peut pas lire une autre table.

## Workflow des statuts

```mermaid
stateDiagram-v2
    state "Nouveau" as NEW
    state "En attente" as PENDING
    state "En cours" as IN_PROGRESS
    state "Résolu" as RESOLVED
    state "Fermé" as CLOSED
    [*] --> NEW
    NEW --> IN_PROGRESS: technicien
    NEW --> PENDING: technicien
    NEW --> CLOSED: technicien, par exemple un doublon
    PENDING --> IN_PROGRESS: technicien, ou réponse du client
    PENDING --> RESOLVED
    PENDING --> CLOSED
    IN_PROGRESS --> PENDING: question au client
    IN_PROGRESS --> RESOLVED
    RESOLVED --> CLOSED: technicien ou client qui confirme
    RESOLVED --> IN_PROGRESS: réouverture, technicien ou client
    CLOSED --> [*]
```

Le tableau des transitions est un dictionnaire dans `tickets/services.py`. Le client n'a que deux actions, sur un ticket résolu : confirmer ou rouvrir. Chaque changement est verrouillé (`SELECT ... FOR UPDATE`) puis tracé dans `TicketEvent`.

## Tests

- **pytest-django** et **factory_boy** ; 178 tests, couverture 92 % (`pytest --cov`).
- Les tests tournent sur un vrai PostgreSQL (localement dans Docker, en CI dans un service GitHub Actions) : les contraintes `CHECK`, le JSONB et le SQL brut sont testés pour de vrai.
- Aucun test n'appelle un vrai modèle d'IA : fournisseur simulé et `httpx.MockTransport` (voir [ia.md](ia.md)).
- Une matrice de permissions teste chaque rôle sur chaque page (`accounts/tests/test_auth_and_permissions.py`).
- Le tableau de bord a un test qui vérifie que le nombre de requêtes SQL ne dépend pas du volume de données.

## Livraison

```mermaid
flowchart LR
    G[git push] --> CI[GitHub Actions]
    CI --> L[Ruff : style et erreurs]
    CI --> M[makemigrations --check]
    CI --> T[pytest sur PostgreSQL 17]
```

- **Image Docker en deux étapes** : une étape Node compile le CSS Tailwind, l'image finale (Python, Gunicorn, WhiteNoise) ne contient pas Node et tourne avec un utilisateur non privilégié.
- **Docker Compose** : PostgreSQL et l'application ; Ollama tourne sur la machine hôte, joint par `host.docker.internal`.
- Les fichiers statiques sont servis par WhiteNoise (noms avec empreinte, compression), sans serveur web séparé.

## Arborescence

```text
workflow-ai/
├── config/            réglages, routes racine
├── accounts/          utilisateur, rôles, permissions, connexion
├── customers/         entreprises clientes
├── tickets/           tickets, workflow, commentaires, interventions, seed_demo
├── ai/
│   ├── providers/     interface, Ollama, simulé
│   ├── prompts.py     textes envoyés au modèle
│   ├── schemas.py     forme d'une réponse valide (Pydantic)
│   └── services.py    cache, quota, erreurs, validation humaine
├── dashboard/         indicateurs (queries.py) et page
├── common/            outils partagés
├── templates/         gabarit de base, connexion, pages d'erreur
├── assets/css/        source Tailwind (compilée vers static/css/app.css)
├── docs/              cette documentation
├── Dockerfile, docker-compose.yml
└── .github/workflows/ci.yml
```
