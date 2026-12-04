# Sécurité et confidentialité

Ce document liste les risques pris en compte, la mesure appliquée, où elle se trouve dans le code et comment elle est vérifiée. La dernière section dit ce qui **n'est pas** couvert.

## Qui peut faire quoi

| Action | Client | Technicien | Responsable | Administrateur |
|---|:-:|:-:|:-:|:-:|
| Voir les tickets | les siens (son entreprise) | tous | tous | tous |
| Créer un ticket | pour son entreprise | oui | oui | oui |
| Commenter | oui, jamais en note interne | oui | oui | oui |
| Voir les notes internes | non | oui | oui | oui |
| Confirmer ou rouvrir un ticket résolu | oui | oui | oui | oui |
| Modifier catégorie, priorité, assignation | non | oui | oui | oui |
| Changer le statut (workflow complet) | non | oui | oui | oui |
| Prendre en charge | non | oui | non | non |
| Gérer les interventions | non | oui | oui | oui |
| Assistant IA, tableau de bord | non | oui | oui | oui |
| Voir les clients | non | oui | oui | oui |
| Créer ou modifier un client | non | non | oui | oui |
| Supprimer un ticket | non | non | non | oui |

Toutes ces règles sont dans un seul fichier, `accounts/permissions.py`. La matrice est testée page par page dans `accounts/tests/test_auth_and_permissions.py` ; un test échoue si un rôle n'y figure pas.

## Mesures

| Risque | Mesure | Où | Vérifié par |
|---|---|---|---|
| Page oubliée sans contrôle de connexion | `LoginRequiredMiddleware` : toute page exige une connexion, sauf exception explicite (la page de connexion) | `config/settings.py` | test « anonyme redirigé vers la connexion » |
| Un client lit le ticket d'une autre entreprise en changeant le numéro dans l'URL (IDOR) | toutes les vues partent de `Ticket.objects.visible_to(user)` ; un ticket hors périmètre renvoie **404**, pas 403, pour ne pas confirmer qu'il existe | `tickets/models.py` | matrice des permissions |
| Un client force un champ (autre entreprise, note interne) en modifiant le formulaire | formulaires en liste blanche de champs ; le service impose l'entreprise du client et `is_internal=False` quelle que soit la requête | `tickets/forms.py`, `tickets/services.py` | tests de services |
| Falsification de requête (CSRF) | protection Django sur tout POST ; HTMX envoie le jeton dans l'en-tête `X-CSRFToken` ; déconnexion en POST uniquement | `templates/base.html`, `accounts/urls.py` | test « la déconnexion refuse GET » |
| Injection SQL | ORM partout ; l'unique requête SQL brute passe ses valeurs en paramètres | `dashboard/queries.py` | revue de code |
| Injection de HTML / JavaScript (XSS) | échappement automatique des gabarits ; aucun `|safe` ni `mark_safe` ; les badges sont construits avec `format_html` | gabarits, `tickets/templatetags/` | revue de code |
| Affichage dans une iframe (clickjacking) | `X_FRAME_OPTIONS = "DENY"` | `config/settings.py` | — |
| Deux actions simultanées sur un ticket | verrou `SELECT ... FOR UPDATE` dans les services | `tickets/services.py` | — |
| Mots de passe | hachage PBKDF2 de Django, validateurs de robustesse | `config/settings.py` | — |

## Secrets

- Aucune clé ni mot de passe dans le code : tout est lu depuis des variables d'environnement (`.env` en local, ignoré par Git ; `.env.example` documente les variables avec des valeurs factices).
- La CI utilise une clé factice déclarée comme telle (`ci-only-not-secret`).
- Sur le dépôt GitHub, la détection de secrets avec blocage au `git push` et les mises à jour de sécurité Dependabot sont activées.
- Le mot de passe des comptes de démonstration (`demo-pass-2026`) est public **volontairement** : il ne protège que des données fictives et sert à la démonstration. Il ne doit pas exister sur un serveur réel.

## Confidentialité et IA

- **Aucune donnée ne quitte la machine** : le modèle tourne localement (Ollama).
- **Minimisation** : le prompt contient le problème, pas l'identité. Les auteurs des messages deviennent « Client » ou « Technicien » ; ni nom, ni e-mail, ni téléphone, ni nom d'entreprise. Un test le vérifie.
- **Journaux sans contenu** : un appel IA est journalisé avec le numéro du ticket, le modèle, la latence, le nombre de jetons et le résultat, jamais le texte. Un test vérifie qu'aucun mot du ticket n'apparaît dans les journaux.
- **Pas de stockage du prompt** : la base garde la réponse validée et une empreinte SHA-256 de l'entrée (pour le cache), pas le texte envoyé.
- **Injection de prompt** : le texte du client est encadré par des balises `<ticket>` et présenté comme une donnée ; la réponse doit respecter un schéma strict ; et surtout, rien n'est appliqué sans validation humaine.
- Les clients ne voient jamais le panneau IA ; ses URL renvoient 403 pour eux.

## Ce qui n'est pas couvert (à faire avant une mise en production)

- **HTTPS** : `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` et HSTS sont à activer derrière un proxy HTTPS. Ils ne le sont pas ici, car la démonstration tourne en HTTP sur `localhost`.
- **Tentatives de connexion** : pas de limitation du nombre d'essais (par exemple avec `django-axes`), pas de double authentification.
- **Limitation de débit** des appels IA par utilisateur : seul un quota global par jour existe.
- **Journal d'audit** des actions faites dans l'interface d'administration Django (en dehors de l'historique Django intégré).
- **Données personnelles (RGPD)** : pas de durée de conservation ni d'export ou d'effacement à la demande d'un client.
