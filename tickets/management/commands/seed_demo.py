"""Load a fictitious, reproducible demo dataset.

    python manage.py seed_demo            # refuses if data already exists
    python manage.py seed_demo --reset    # deletes demo data, then reloads it

Every name, company and e-mail address is invented (domains in .example,
reserved for documentation). The random generator is seeded, so two runs
produce the same tickets, statuses and comments.
"""

import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from customers.models import Customer
from tickets.models import Category, Comment, Intervention, Tag, Ticket, TicketEvent

DEFAULT_PASSWORD = "demo-pass-2026"

CATEGORIES = {
    "Matériel": "Poste de travail, imprimante, écran, périphérique en panne.",
    "Logiciel": "Application qui plante, licence, installation, mise à jour.",
    "Réseau": "Accès internet, Wi-Fi, VPN, serveur de fichiers injoignable.",
    "Comptes et accès": "Mot de passe, compte bloqué, droits d'accès.",
    "Messagerie": "E-mails non reçus, boîte pleine, calendrier partagé.",
    "Sécurité": "Virus, hameçonnage, fuite de données, accès suspect.",
}

TAGS = ["vpn", "imprimante", "wifi", "poste-de-travail", "office", "sauvegarde", "mobile"]

CUSTOMERS = [
    ("Boulangerie Lemaire", "contact@boulangerie-lemaire.example", "01 30 00 00 01"),
    ("Cabinet Durand Avocats", "accueil@durand-avocats.example", "01 30 00 00 02"),
    ("Transports Garnier", "it@transports-garnier.example", "01 30 00 00 03"),
    ("Clinique vétérinaire des Tilleuls", "contact@clinique-tilleuls.example", "01 30 00 00 04"),
]

# username, first name, last name, role, index in CUSTOMERS (clients only)
USERS = [
    ("admin", "Sophie", "Laurent", User.Role.ADMIN, None),
    ("manager", "Claire", "Martin", User.Role.MANAGER, None),
    ("karim", "Karim", "Benali", User.Role.TECHNICIAN, None),
    ("julie", "Julie", "Moreau", User.Role.TECHNICIAN, None),
    ("paul", "Paul", "Lemaire", User.Role.CLIENT, 0),
    ("ines", "Inès", "Durand", User.Role.CLIENT, 1),
    ("marc", "Marc", "Garnier", User.Role.CLIENT, 2),
    ("lea", "Léa", "Petit", User.Role.CLIENT, 3),
]

# title, description, category (None = left for the AI to classify), priority, tags
TICKETS = [
    (
        "Plus d'internet au service comptabilité",
        "Depuis ce matin, aucun poste du service comptabilité n'accède à internet ni au "
        "serveur de fichiers. La clôture mensuelle est demain.",
        None,
        None,
        [],
    ),
    (
        "Message bizarre demandant mon mot de passe",
        "J'ai reçu un e-mail de « la banque » qui me demande de confirmer mon mot de passe "
        "de messagerie via un lien. J'ai cliqué mais je n'ai rien saisi. Est-ce grave ?",
        None,
        None,
        [],
    ),
    (
        "Écran qui clignote",
        "L'écran du poste d'accueil clignote toutes les deux minutes depuis hier. On peut "
        "travailler mais c'est fatigant.",
        None,
        None,
        [],
    ),
    (
        "Installer le logiciel de facturation sur le nouveau PC",
        "Nous avons reçu un nouveau portable pour la commerciale. Il faut y installer notre "
        "logiciel de facturation et récupérer ses fichiers de l'ancien poste.",
        None,
        None,
        [],
    ),
    (
        "L'imprimante du 1er étage n'imprime plus",
        "L'imprimante affiche « bourrage papier » alors qu'il n'y a pas de papier coincé. "
        "Nous avons éteint et rallumé, sans effet.",
        "Matériel",
        Ticket.Priority.MEDIUM,
        ["imprimante"],
    ),
    (
        "VPN impossible depuis le domicile",
        "Je n'arrive plus à me connecter au VPN depuis chez moi. Message : « délai d'attente "
        "dépassé ». Cela marchait la semaine dernière.",
        "Réseau",
        Ticket.Priority.HIGH,
        ["vpn"],
    ),
    (
        "Compte bloqué après plusieurs essais",
        "Mon compte Windows est bloqué après trois mauvais mots de passe. Je ne peux plus "
        "ouvrir ma session.",
        "Comptes et accès",
        Ticket.Priority.HIGH,
        ["poste-de-travail"],
    ),
    (
        "Boîte mail pleine",
        "Je reçois un avertissement : ma boîte aux lettres a atteint sa taille maximale. Je ne "
        "peux plus envoyer de messages.",
        "Messagerie",
        Ticket.Priority.MEDIUM,
        ["office"],
    ),
    (
        "Excel se ferme tout seul",
        "Excel se ferme sans message quand j'ouvre le fichier des plannings. Les autres "
        "fichiers s'ouvrent normalement.",
        "Logiciel",
        Ticket.Priority.MEDIUM,
        ["office"],
    ),
    (
        "Wi-Fi très lent en salle de réunion",
        "Le Wi-Fi de la salle de réunion est très lent, les visioconférences coupent "
        "régulièrement.",
        "Réseau",
        Ticket.Priority.MEDIUM,
        ["wifi"],
    ),
    (
        "Sauvegarde du serveur en échec",
        "Le rapport de sauvegarde de cette nuit indique un échec sur le serveur de fichiers. "
        "C'est la deuxième nuit d'affilée.",
        "Matériel",
        Ticket.Priority.CRITICAL,
        ["sauvegarde"],
    ),
    (
        "Accès au dossier partagé RH",
        "La nouvelle assistante RH doit avoir accès au dossier partagé « Ressources humaines » "
        "en lecture et écriture.",
        "Comptes et accès",
        Ticket.Priority.LOW,
        [],
    ),
    (
        "Téléphone professionnel ne synchronise plus les mails",
        "Mon téléphone professionnel ne reçoit plus les e-mails depuis la mise à jour du "
        "système. Le calendrier ne se met plus à jour non plus.",
        "Messagerie",
        Ticket.Priority.MEDIUM,
        ["mobile"],
    ),
    (
        "Alerte antivirus sur un poste",
        "L'antivirus a affiché une alerte « menace détectée et mise en quarantaine » sur le "
        "poste de la réception.",
        "Sécurité",
        Ticket.Priority.HIGH,
        ["poste-de-travail"],
    ),
    (
        "Licence du logiciel de comptabilité expirée",
        "Le logiciel de comptabilité indique que la licence expire dans 3 jours.",
        "Logiciel",
        Ticket.Priority.HIGH,
        [],
    ),
    (
        "Souris et clavier sans fil ne répondent plus",
        "Le clavier et la souris sans fil du poste de direction ne répondent plus, même avec "
        "des piles neuves.",
        "Matériel",
        Ticket.Priority.LOW,
        ["poste-de-travail"],
    ),
    (
        "Lenteurs générales sur le logiciel métier",
        "Le logiciel de gestion des tournées est très lent depuis lundi, chaque écran met "
        "plusieurs secondes à s'afficher.",
        "Logiciel",
        Ticket.Priority.HIGH,
        [],
    ),
    (
        "Mot de passe oublié pour le portail fournisseur",
        "J'ai oublié mon mot de passe du portail fournisseur et le lien de réinitialisation "
        "ne m'arrive pas.",
        "Comptes et accès",
        Ticket.Priority.LOW,
        [],
    ),
]

# Status of categorised tickets, in order (the first four tickets stay NEW).
STATUS_PLAN = [
    Ticket.Status.IN_PROGRESS,
    Ticket.Status.IN_PROGRESS,
    Ticket.Status.RESOLVED,
    Ticket.Status.PENDING,
    Ticket.Status.CLOSED,
    Ticket.Status.RESOLVED,
    Ticket.Status.IN_PROGRESS,
    Ticket.Status.CLOSED,
    Ticket.Status.NEW,
    Ticket.Status.RESOLVED,
    Ticket.Status.PENDING,
    Ticket.Status.CLOSED,
    Ticket.Status.IN_PROGRESS,
    Ticket.Status.RESOLVED,
]

TECH_COMMENTS = [
    "Je prends le ticket, je regarde cela dans la journée.",
    "Pouvez-vous me dire si le problème touche d'autres collègues ?",
    "Correctif appliqué, merci de confirmer que tout fonctionne.",
]
CLIENT_COMMENTS = [
    "Merci, le problème touche aussi deux collègues.",
    "C'est bon pour nous, tout fonctionne à nouveau.",
]
INTERNAL_NOTES = [
    "Note interne : le contrat de maintenance de ce client couvre le matériel.",
    "Note interne : penser à vérifier les journaux du pare-feu.",
]


class Command(BaseCommand):
    help = "Charge un jeu de données de démonstration fictif et reproductible."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset", action="store_true", help="Supprime les données existantes avant."
        )
        parser.add_argument(
            "--password", default=DEFAULT_PASSWORD, help="Mot de passe des comptes de démo."
        )

    @transaction.atomic  # all or nothing: a failure leaves the database untouched
    def handle(self, *args, **options):
        if options["reset"]:
            self._delete_demo_data()
        elif Customer.objects.exists() or Ticket.objects.exists():
            self.stdout.write(
                self.style.WARNING(
                    "Des données existent déjà. Relancez avec --reset pour les remplacer."
                )
            )
            return

        self.rng = random.Random(42)  # same seed, same dataset
        self.now = timezone.now()

        categories = {
            name: Category.objects.create(name=name, description=description)
            for name, description in CATEGORIES.items()
        }
        tags = {name: Tag.objects.create(name=name) for name in TAGS}
        customers = [
            Customer.objects.create(name=name, contact_email=email, phone=phone)
            for name, email, phone in CUSTOMERS
        ]
        users = self._create_users(customers, options["password"])
        self._create_tickets(customers, users, categories, tags)

        self.stdout.write(
            self.style.SUCCESS(
                f"Données de démo chargées : {len(customers)} clients, {len(users)} utilisateurs, "
                f"{Ticket.objects.count()} tickets, {Comment.objects.count()} commentaires, "
                f"{Intervention.objects.count()} interventions, "
                f"{TicketEvent.objects.count()} événements."
            )
        )

    def _delete_demo_data(self):
        # Order matters because of on_delete=PROTECT: tickets first (their comments,
        # events and interventions follow by CASCADE), then users, then customers.
        Ticket.objects.all().delete()
        demo_usernames = [username for username, *_ in USERS]
        User.objects.filter(Q(username__in=demo_usernames) | Q(role=User.Role.CLIENT)).delete()
        Customer.objects.all().delete()
        Category.objects.all().delete()
        Tag.objects.all().delete()

    def _create_users(self, customers, password):
        users = {}
        for username, first_name, last_name, role, customer_index in USERS:
            user = User(
                username=username,
                first_name=first_name,
                last_name=last_name,
                email=f"{username}@workflow-ai.example",
                role=role,
                customer=customers[customer_index] if customer_index is not None else None,
                is_staff=role == User.Role.ADMIN,  # only the admin opens /admin/
                is_superuser=role == User.Role.ADMIN,
            )
            user.set_password(password)  # hashed, never stored in clear
            user.save()
            users[username] = user
        return users

    def _create_tickets(self, customers, users, categories, tags):
        technicians = [users["karim"], users["julie"]]
        manager = users["manager"]
        clients_by_customer = {u.customer_id: u for u in users.values() if u.is_client}
        statuses = iter(STATUS_PLAN)

        for index, (title, description, category, priority, tag_names) in enumerate(TICKETS):
            customer = customers[index % len(customers)]
            author = clients_by_customer[customer.pk]
            created_at = self.now - timedelta(
                days=self.rng.randint(0, 25), hours=self.rng.randint(0, 8)
            )
            status = Ticket.Status.NEW if category is None else next(statuses)
            if status != Ticket.Status.NEW:
                # Its replayed life cycle lasts up to ~26 h: started 2 days ago at
                # least, no comment or event ends up dated in the future.
                created_at = min(created_at, self.now - timedelta(days=2))

            ticket = Ticket.objects.create(
                title=title,
                description=description,
                customer=customer,
                created_by=author,
                category=categories.get(category),
                priority=priority or Ticket.Priority.MEDIUM,
                status=Ticket.Status.NEW,
                created_at=created_at,
            )
            ticket.tags.set([tags[name] for name in tag_names])
            self._event(ticket, author, TicketEvent.Type.CREATED, at=created_at)

            if status != Ticket.Status.NEW:
                self._progress(ticket, status, author, manager, self.rng.choice(technicians))

    def _progress(self, ticket, final_status, author, manager, technician):
        """Replay a plausible life cycle up to final_status, with its history."""
        clock = ticket.created_at + timedelta(minutes=self.rng.randint(15, 90))

        ticket.assigned_to = technician
        self._event(ticket, manager, TicketEvent.Type.ASSIGNED, new=str(technician), at=clock)
        self._status(ticket, Ticket.Status.IN_PROGRESS, technician, clock)
        Comment.objects.create(
            ticket=ticket, author=technician, body=TECH_COMMENTS[0], created_at=clock
        )

        if final_status == Ticket.Status.PENDING:
            clock += timedelta(hours=2)
            Comment.objects.create(
                ticket=ticket, author=technician, body=TECH_COMMENTS[1], created_at=clock
            )
            self._status(ticket, Ticket.Status.PENDING, technician, clock)

        if final_status in (
            Ticket.Status.IN_PROGRESS,
            Ticket.Status.RESOLVED,
            Ticket.Status.CLOSED,
        ):
            clock += timedelta(hours=1)
            Comment.objects.create(
                ticket=ticket,
                author=technician,
                body=self.rng.choice(INTERNAL_NOTES),
                is_internal=True,
                created_at=clock,
            )
            done = final_status != Ticket.Status.IN_PROGRESS
            start = clock + timedelta(hours=1)
            end = start + timedelta(minutes=self.rng.choice([30, 45, 60, 90, 120]))
            Intervention.objects.create(
                ticket=ticket,
                technician=technician,
                description="Diagnostic sur place et application du correctif.",
                status=Intervention.Status.DONE if done else Intervention.Status.IN_PROGRESS,
                started_at=start,
                ended_at=end if done else None,
                created_at=clock,
            )
            self._event(ticket, technician, TicketEvent.Type.INTERVENTION_ADDED, at=clock)
            clock = end

        if final_status in (Ticket.Status.RESOLVED, Ticket.Status.CLOSED):
            Comment.objects.create(
                ticket=ticket, author=technician, body=TECH_COMMENTS[2], created_at=clock
            )
            ticket.resolved_at = clock
            self._status(ticket, Ticket.Status.RESOLVED, technician, clock)

        if final_status == Ticket.Status.CLOSED:
            clock += timedelta(hours=self.rng.randint(2, 20))
            Comment.objects.create(
                ticket=ticket, author=author, body=CLIENT_COMMENTS[1], created_at=clock
            )
            self._status(ticket, Ticket.Status.CLOSED, manager, clock)

        ticket.save()

    def _status(self, ticket, new_status, actor, at):
        self._event(
            ticket, actor, TicketEvent.Type.STATUS_CHANGED, old=ticket.status, new=new_status, at=at
        )
        ticket.status = new_status

    @staticmethod
    def _event(ticket, actor, event_type, old="", new="", at=None):
        TicketEvent.objects.create(
            ticket=ticket,
            actor=actor,
            event_type=event_type,
            old_value=old,
            new_value=new,
            created_at=at or timezone.now(),
        )
