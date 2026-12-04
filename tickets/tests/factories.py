import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from accounts.tests.factories import ClientUserFactory, UserFactory
from customers.tests.factories import CustomerFactory
from tickets.models import Category, Comment, Intervention, Tag, Ticket


class CategoryFactory(DjangoModelFactory):
    class Meta:
        model = Category
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Catégorie {n}")


class TagFactory(DjangoModelFactory):
    class Meta:
        model = Tag
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"tag-{n}")


class TicketFactory(DjangoModelFactory):
    class Meta:
        model = Ticket

    title = factory.Sequence(lambda n: f"Problème n°{n}")
    description = "L'imprimante du deuxième étage n'imprime plus."
    customer = factory.SubFactory(CustomerFactory)
    # The author is a client of the same customer as the ticket.
    created_by = factory.SubFactory(ClientUserFactory, customer=factory.SelfAttribute("..customer"))


class CommentFactory(DjangoModelFactory):
    class Meta:
        model = Comment

    ticket = factory.SubFactory(TicketFactory)
    author = factory.SubFactory(UserFactory)
    body = "J'ai redémarré le poste, sans effet."


class InterventionFactory(DjangoModelFactory):
    class Meta:
        model = Intervention

    ticket = factory.SubFactory(TicketFactory)
    technician = factory.SubFactory(UserFactory)
    description = "Remplacement du câble réseau."
    started_at = factory.LazyFunction(timezone.now)
