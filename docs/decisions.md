# Choix techniques

Chaque choix est présenté de la même façon : ce qui a été choisi, l'alternative écartée, pourquoi, et la limite assumée. Les choix qui touchent à la sécurité sont détaillés dans [securite.md](securite.md), ceux de l'IA dans [ia.md](ia.md).

## Interface

### 1. Rendu serveur + HTMX plutôt qu'une application React

- **Choix** : gabarits Django ; HTMX remplace des fragments (filtres de la liste, commentaires, panneau IA).
- **Alternative** : API REST (Django REST Framework) + React.
- **Pourquoi** : une seule base de code, une seule couche de validation et de permissions (côté serveur), pas de duplication des règles dans le navigateur. Pour un outil interne de gestion, l'interactivité nécessaire est modeste.
- **Limite** : pour une interface très riche (glisser-déposer, mises à jour en temps réel), un framework JavaScript serait plus adapté. Pas d'API publique pour une application mobile.

### 2. Tailwind compilé et HTMX copié dans le dépôt

- **Choix** : Tailwind v4 compilé par son outil en ligne de commande ; `htmx.min.js` versionné dans `static/vendor/`.
- **Alternative** : liens vers un CDN.
- **Pourquoi** : le CSS final ne contient que les classes utilisées ; l'application fonctionne sans accès Internet et ne dépend d'aucun serveur tiers (pas de fuite d'adresse IP des utilisateurs vers un CDN).
- **Limite** : une étape de compilation (Node) ; une classe ajoutée dans un gabarit n'existe qu'après recompilation (`npm run watch:css` en développement).

### 3. Graphiques en HTML et CSS

- **Choix** : barres dessinées avec des `div` et une largeur en pourcentage ; valeurs toujours écrites ; tableau de données sous l'histogramme.
- **Alternative** : Chart.js.
- **Pourquoi** : aucune dépendance, rendu immédiat, lisible au lecteur d'écran, chaque barre est un lien vers la liste filtrée.
- **Limite** : pas de zoom ni de courbes complexes.

## Données

### 4. PostgreSQL uniquement, y compris pour les tests

- **Choix** : PostgreSQL 17 partout (développement, tests, CI, Docker).
- **Alternative** : SQLite en développement et en tests.
- **Pourquoi** : le projet s'appuie sur des fonctions propres à PostgreSQL (JSONB, `COUNT ... FILTER`, `generate_series`, `SELECT ... FOR UPDATE`) ; tester sur un autre moteur que la production cacherait des erreurs.
- **Limite** : il faut Docker pour lancer les tests.

### 5. Utilisateur personnalisé dès la première migration

- **Choix** : `accounts.User` hérite d'`AbstractUser` et ajoute `role` et `customer`.
- **Alternative** : le `User` fourni par Django et un modèle « profil » à côté.
- **Pourquoi** : la documentation Django recommande de le faire avant la première migration ; le changer ensuite est une opération lourde. Le rôle est lu partout : il doit être sur l'utilisateur, sans jointure.
- **Limite** : aucune notable.

### 6. Un champ « rôle » plutôt que les groupes et permissions de Django

- **Choix** : quatre rôles fixes (administrateur, responsable, technicien, client) et des fonctions de permission dans `accounts/permissions.py`.
- **Alternative** : `Group` et `Permission` de Django, configurables dans l'administration.
- **Pourquoi** : les règles réelles dépendent aussi des données (« ses propres tickets », « ticket ouvert ») ; des fonctions Python lisibles et testées par une matrice expriment cela mieux que des cases à cocher.
- **Limite** : ajouter un rôle demande une modification de code (c'est voulu : un rôle change la sécurité).

### 7. Priorité stockée en entier

- **Choix** : `IntegerChoices` (1 basse … 4 critique).
- **Alternative** : du texte (`"LOW"`, `"HIGH"`…).
- **Pourquoi** : `ORDER BY priority` donne l'ordre métier ; en texte, l'ordre alphabétique placerait « CRITICAL » avant « LOW » et « MEDIUM » en dernier.
- **Limite** : la base contient des nombres, lisibles seulement avec leur libellé.

### 8. Un seul historique (`TicketEvent`)

- **Choix** : une table d'événements alimentée par les services (création, statut, priorité, catégorie, assignation, commentaire, intervention, suggestion IA appliquée).
- **Alternative** : `django-simple-history` (copie complète de chaque version).
- **Pourquoi** : on enregistre des événements métier lisibles (« Priorité : Moyenne → Critique ») plutôt que des copies de lignes ; c'est aussi la source du fil d'activité du tableau de bord.
- **Limite** : un champ non suivi (le titre, par exemple) ne laisse pas de trace.

### 9. Interventions dans l'application `tickets`

- **Choix** : pas d'application séparée.
- **Pourquoi** : une intervention n'existe pas sans ticket ; séparer aurait créé des dépendances croisées sans bénéfice.
- **Limite** : l'application `tickets` est la plus grosse ; à découper si elle continue de grandir.

## Code métier

### 10. Une couche service

- **Choix** : les vues valident puis appellent `tickets/services.py` ; chaque opération est une transaction qui écrit aussi l'historique.
- **Alternative** : logique dans les vues ou dans les méthodes `save()` des modèles.
- **Pourquoi** : une même règle est déclenchée depuis plusieurs écrans ; elle est testable sans HTTP ; la transaction garantit que le changement et sa trace sont enregistrés ensemble ou pas du tout.
- **Limite** : un peu plus de fichiers que l'approche « tout dans la vue ».

### 11. Machine à états dans un dictionnaire

- **Choix** : `STAFF_TRANSITIONS` et `CLIENT_TRANSITIONS`, deux dictionnaires « statut → statuts autorisés ».
- **Alternative** : la bibliothèque `django-fsm`.
- **Pourquoi** : une douzaine de lignes lisibles par n'importe qui, pas de dépendance ; les boutons affichés sont calculés à partir du même tableau, donc l'interface ne propose jamais une transition refusée.
- **Limite** : pas de diagramme généré automatiquement (il est dessiné dans [architecture.md](architecture.md)).

### 12. Verrou sur le ticket pendant un changement

- **Choix** : `SELECT ... FOR UPDATE` avant un changement de statut, une prise en charge, un commentaire, une intervention ou l'application d'une suggestion IA.
- **Pourquoi** : deux techniciens qui cliquent en même temps sont servis l'un après l'autre, et la décision se prend sur l'état réel en base, pas sur la page affichée une minute plus tôt.
- **Limite** : aucune à ce volume.

## Requêtes

### 13. Le SQL brut, une seule fois

- **Choix** : tout passe par l'ORM, sauf la série « tickets créés par jour ».
- **Pourquoi** : pour obtenir aussi les jours sans ticket, il faut fabriquer un calendrier (`generate_series`) et le joindre ; l'ORM ne sait pas le faire. Les valeurs sont passées en paramètres.
- **Limite** : cette requête est propre à PostgreSQL (assumé, voir le choix 4).

### 14. Tableau de bord à nombre de requêtes constant

- **Choix** : une fonction par requête dans `dashboard/queries.py` ; agrégats conditionnels ; `select_related` pour l'activité récente.
- **Pourquoi** : éviter le problème N+1 (une requête par ligne affichée). Un test vérifie que 2 ou 40 tickets donnent le même nombre de requêtes.
- **Limite** : les chiffres sont recalculés à chaque visite ; à grande échelle, mettre la page en cache quelques minutes.

## Intelligence artificielle (résumé, détail dans [ia.md](ia.md))

### 15. Modèle local avec Ollama

- **Choix** : `qwen3:4b-instruct` servi par Ollama sur la machine.
- **Alternative** : une API en ligne (OpenAI, Anthropic, Mistral).
- **Pourquoi** : coût nul ; les données des clients ne quittent pas la machine ; le fournisseur est derrière une interface, donc une API en ligne se branche en écrivant une seule classe.
- **Limite** : un petit modèle se trompe plus qu'un grand ; il faut une machine capable de le faire tourner.

### 16. L'IA propose, l'humain décide

- **Choix** : l'IA écrit une `AISuggestion`, jamais le ticket ; un technicien accepte (éventuellement en corrigeant) ou rejette.
- **Pourquoi** : la classification et la priorité sont des décisions métier ; un modèle peut se tromper ou être manipulé par le texte du client.
- **Limite** : un clic de plus pour le technicien.

### 17. Appels IA synchrones

- **Choix** : l'appel au modèle se fait pendant la requête, mais le panneau IA est chargé après la page.
- **Alternative** : une file de tâches (Celery + Redis).
- **Pourquoi** : simple, suffisant pour une démonstration avec des réponses en 3 à 5 secondes, et la page du ticket n'attend jamais le modèle.
- **Limite** : pendant l'appel, un processus du serveur est occupé. En production, l'appel irait dans une tâche Celery (prévu après la présentation).

## Outillage

### 18. pytest et factory_boy

- **Choix** : pytest-django, factories, fixtures.
- **Alternative** : `unittest` de Django avec des fixtures JSON.
- **Pourquoi** : tests plus courts, paramétrage (`@pytest.mark.parametrize`) pour la matrice des permissions, données de test construites en une ligne.

### 19. Ruff

- **Choix** : un seul outil pour le style et la détection d'erreurs.
- **Alternative** : Black + Flake8 + isort.
- **Pourquoi** : un outil, une configuration, très rapide.

### 20. WhiteNoise et Gunicorn

- **Choix** : Gunicorn sert l'application, WhiteNoise sert les fichiers statiques.
- **Alternative** : Nginx devant Gunicorn.
- **Pourquoi** : un seul conteneur suffit pour ce projet ; WhiteNoise gère la compression et le cache longue durée (noms avec empreinte).
- **Limite** : derrière un vrai domaine, on ajouterait un proxy pour HTTPS.
